"""End-to-end API checks against live Open-Meteo data. Run from backend/: python test_api.py

Uses FastAPI's TestClient without the startup event, so the heavy image models are not loaded.
"""
import json
from pathlib import Path
import math
import os

os.environ["CROPCAST_AI"] = "off"  # the rule-based advisor is tested here; the AI tools are tested directly below

import tempfile

from fastapi.testclient import TestClient

import app as backend
import farmer_tools
import field_site
import nwp_advisory
import push

# Tests never write production data: the live forecast log, push subscriptions, farmer reports and the site cache all
# go to a temporary folder (docs/audit/Q_current_state_audit.md section 6).
_TMP = Path(tempfile.mkdtemp(prefix="cropcast_test_"))
nwp_advisory.LOG = _TMP / "live_log.jsonl"
push.SUBS_FILE = _TMP / "push_subs.json"
farmer_tools.FEEDBACK_LOG, farmer_tools.CROP_LOG, farmer_tools.LOSS_LOG = (_TMP / f for f in (
    "feedback.jsonl", "crop_reports.jsonl", "loss_reports.jsonl"))
field_site.CACHE = _TMP / "site_cache.json"

client = TestClient(backend.app)


def check_forecast(f):
    assert len(f["days"]) == 6, len(f["days"])  # a missing day (e.g. the 00:00-05:30 IST UTC-date bug) must fail
    for d in f["days"]:
        assert 1 <= d["lead"] <= 6
        for v, q in d["quantiles"].items():
            vals = [q[k] for k in ("p05", "p25", "p50", "p75", "p95")]
            assert all(math.isfinite(x) for x in vals), (v, q)
            assert vals == sorted(vals), (v, q)  # non-crossing quantiles
            if v == "precip":
                assert vals[0] >= 0
        if "tmax" in d["quantiles"] and "tmin" in d["quantiles"]:
            assert d["quantiles"]["tmax"]["p50"] > d["quantiles"]["tmin"]["p50"]
        assert all(0 <= p <= 1 for p in d["hazards"].values()), d["hazards"]


def check_logic():
    """Offline checks of the field-work rules, variety-adjusted stages and crop advice."""
    backend.crop_classifier.self_check()  # leaf check: no diagnosis for non-leaves, non-rice or unsure photos
    N = backend.nwp_advisory
    import decisions  # field-work calls: the verified cost-loss rule (go when the chance rain spoils the job < C/L)
    decisions.self_check()
    day = lambda r5, r35, r25, **wx: {"hazards": {"rain_5": r5, "rain_35": r35, "rain_2.5": r25}, "wx": wx}
    w = N.work_windows([day(0.05, 0.0, 0.05), day(0.05, 0.0, 0.05), day(0.6, 0.4, 0.8)])
    assert (w[0]["spray"], w[0]["fertiliser"], w[0]["drying"]) == ("good", "good", "good"), w[0]
    assert w[1]["drying"] == "avoid" and w[1]["fertiliser"] == "check"  # the job's second day is wet
    assert w[2]["spray"] == "avoid" and w[2]["risk"]["spray"] == 0.6
    assert N.work_windows([{"hazards": {}}])[0]["spray"] is None
    windy = [day(0.05, 0.0, 0.05, wind_morning=22, rh_min=85), day(0.05, 0.0, 0.05)]
    w = N.work_windows(windy)[0]
    assert w["spray"] == "check" and w["why"]["spray"] == "windy_morning" and w["drying"] == "check", w
    assert w["fertiliser"] == "good"  # wind and humidity never block fertiliser
    gust = [{"date": "2026-11-05", "wx": {"gust_max": 62}}]
    assert N.wind_alerts("banana", gust)[0]["kind"] == "strong_wind" and N.wind_alerts("rice", [{"date": "x", "wx": {}}]) == []
    sow, ts = "2026-09-01", lambda n: N.pd.Timestamp("2026-09-01") + N.pd.Timedelta(days=n - 1)
    assert N._stage(ts(60), "Mundakan", sow) == "Panicle"                        # 110-day: panicle initiation ~day 45
    assert N._stage(ts(80), "Mundakan", sow) == "Flowering"                      # heading ~30 days before maturity
    assert N._stage(ts(105), "Mundakan", sow) == "Maturity"
    assert N._stage(ts(60), "Mundakan", sow, 135) == "Vegetative"                # long variety: still tillering
    assert N._stage(ts(105), "Mundakan", sow, 135) == "Flowering"                # 80 + 25 days
    assert N._stage(ts(10), "Mundakan", sow, 135) == "Germination"
    assert N._stage(ts(62), "Mundakan", sow, 90) == "Flowering"                  # short variety flowers ~day 60
    assert N._stage(N.pd.Timestamp("2027-03-05"), "Puncha", None) == "Flowering"  # usual Puncha sowing 15 Dec
    days = [{"rice_stage": "Flowering", "hazards": {"heat_35": 0.8, "dry_day": 0.9}, "advice": [], "advice_ml": []} for _ in range(6)]
    alerts = N.crop_advice("rice", days)
    assert "5-7 cm standing water" in days[0]["advice"][0] and alerts == []
    days = [{"rice_stage": None, "hazards": {"dry_day": 0.9}, "advice": [], "advice_ml": []} for _ in range(6)]
    assert [a["kind"] for a in N.crop_advice("coconut", days)] == ["dry_spell"]

    # disease weather: wet + humid -> blast (rice, vegetative); dry -> nothing; 3 wet days in a row -> bud rot
    mk = lambda dry, stage="Vegetative": [{"date": f"2026-11-0{i + 1}", "rice_stage": stage,
                                           "hazards": {"dry_day": p, "rain_35": 0.1},
                                           "quantiles": {"tmax": {"p50": 31}, "tmin": {"p50": 24}}} for i, p in enumerate(dry)]
    rh_wet = {f"2026-11-0{i + 1}": (95, 70) for i in range(6)}
    r, sig = N.disease_risk("rice", mk([0.2, 0.3, 0.2, 0.8, 0.3, 0.9]), rh_wet)
    assert [x["id"] for x in r][:1] == ["blast"] and r[0]["level"] == "high" and sig["wet_days"] == 4, (r, sig)
    assert "sheath_blight" in [x["id"] for x in r]  # warm (31/24 C) and RH 95% on 6 days
    assert N.disease_risk("rice", mk([0.9] * 6), {k: (60, 40) for k in rh_wet})[0] == []
    assert N.disease_risk("rice", mk([0.2] * 6, "Maturity"), rh_wet)[0][0]["id"] in ("bph", "glume")  # no blast at maturity
    assert [x["id"] for x in N.disease_risk("coconut", mk([0.2, 0.2, 0.2, 0.9, 0.9, 0.9]), {})[0]] == ["bud_rot"]
    assert N.disease_risk("coconut", mk([0.2, 0.9, 0.2, 0.9, 0.2, 0.9]), {})[0] == []  # never 3 wet days running


def main():
    check_logic()
    for crop in ("coconut", "banana", "tapioca", "vegetables"):
        r = client.get("/api/forecast/Chittur", params={"crop": crop})
        assert r.status_code == 200 and r.json()["crop"] == crop, r.text
        assert all("work" in d and "normal" in d and d["focus_hazard"] for d in r.json()["days"])
    assert client.get("/api/forecast/Chittur", params={"crop": "wheat"}).status_code == 400
    assert client.get("/api/forecast/Chittur", params={"variety_days": 300}).status_code == 400
    locs = client.get("/api/locations").json()
    assert len(locs) >= 12 and "Palakkad" in locs, locs  # 14 once Thrissur and Coimbatore are trained

    r = client.get("/api/forecast/Pattambi", params={"season": "Mundakan", "sowing_date": "2026-10-01"})
    assert r.status_code == 200, r.text
    f = r.json()
    check_forecast(f)
    assert set(f["methods"]) == {"tmax", "tmin", "precip"}
    assert all(d["rice_stage"] for d in f["days"])

    r = client.get("/api/forecast/point", params={"lat": 10.9, "lon": 76.45})
    assert r.status_code == 200, r.text
    check_forecast(r.json())
    assert r.json()["point"]["distance_km"] < 30

    assert client.get("/api/forecast/point", params={"lat": 12.5, "lon": 76.5}).status_code == 400
    assert client.get("/api/forecast/Nowhere").status_code == 404
    assert client.get("/api/forecast/Chittur", params={"sowing_date": "notadate"}).status_code == 422  # was a 500
    assert client.get("/api/forecast/Chittur", params={"sowing_date": "2031-01-01"}).status_code == 400

    d = client.get("/api/forecast/district").json()
    assert len(d) == 14 and sum("error" in x for x in d) == 0, [x for x in d if "error" in x]
    assert {x["location"] for x in d if x["outside_district"]} == {"Thrissur", "Coimbatore"}

    res = client.get("/api/research/results").json()
    assert set(res["best_method"]) == {"tmax", "tmin", "precip"}
    assert res["data"]["leads"] == [1, 2, 3, 4, 5, 6]

    w = client.get("/api/weather/current/Chittur").json()
    assert w["success"] and -5 < w["temperature"] < 50, w

    assert set(f["hazard_methods"]) == set(backend.nwp_advisory.EVENTS), f["hazard_methods"]

    assert client.get("/api/calendar", params={"season": "Puncha"}).status_code == 200
    r = client.get("/api/forecast/Chittur", params={"stage": "Flowering"}).json()
    assert all(d["rice_stage"] == "Flowering" and d["focus_hazard"] == "heat_35" for d in r["days"]), r["days"][0]
    assert client.get("/api/forecast/Chittur", params={"stage": "Booting"}).status_code == 400
    assert client.get("/api/forecast/Chittur", params={"season": "Summer"}).status_code == 400
    cal = client.get("/api/calendar", params={"season": "Mundakan"}).json()
    assert [s["stage"] for s in cal["stages"]][0] == "Germination" and cal["stages"][-1]["end_day"] > 90, cal
    assert client.get("/api/calendar", params={"season": "Summer"}).status_code == 400

    wb = client.get("/api/water", params={"location": "Pattambi", "season": "Mundakan", "sowing_date": "2026-10-01"}).json()
    for day in wb["days"]:
        if day["etc"] is not None:
            assert day["etc"] == round(day["et0"] * day["kc"], 2) and day["deficit"] >= 0, day

    if (backend.RESULTS_FILE.parent / "experiments.json").exists():
        x = client.get("/api/research/experiments").json()
        assert set(x["hazards"]) <= set(backend.nwp_advisory.EVENTS)  # the app adds rain_5 and rain_2.5 for field-work decisions

    a = client.post("/api/ai-agent/query", json={"query": "Should I irrigate my rice in Alathur?"}).json()
    assert a["success"] and a["agent_type"] == "irrigation", a
    assert any(c["record_type"] == "live" for c in a["citations"]), a["citations"]

    # advisor: greeting, practice answer, memory carry-over, honest fallback, no emoji
    ask = lambda q, h=(): client.post("/api/ai-agent/query", json={"query": q, "context": {"location": "Pattambi", "history": list(h)}}).json()
    assert ask("hi")["agent_type"] == "greeting"
    assert ask("How do I control brown plant hopper?")["answer"].startswith("**Brown plant hopper**")
    assert "Blast" in ask("how do I control it?", ["My rice leaves have diamond shaped spots"])["answer"]
    assert ask("What is the capital of France?")["answer"].startswith("I don't have a reliable answer")
    assert all(ord(ch) < 0x2300 or 0x2BFF < ord(ch) < 0x1F000 for ch in ask("Should I irrigate my rice this week?")["answer"])

    # advisor follows the farmer's crop; a crop named in the question wins
    askc = lambda q, crop: client.post("/api/ai-agent/query", json={"query": q, "context": {"location": "Chittur", "crop": crop}}).json()
    assert "banana" in askc("hi", "banana")["answer"]
    assert askc("Leaves have yellow streaks and spots", "banana")["answer"].startswith("**Sigatoka")
    assert "Rhinoceros beetle" in askc("How do I control the pests on my crop?", "coconut")["answer"]
    assert askc("Tapioca leaves are yellow and curled", "rice")["answer"].startswith("**Cassava mosaic")
    assert askc("How do I control stem borer?", "rice")["answer"].startswith("**Stem borer")
    assert "coconut" in askc("Should I irrigate this week?", "coconut")["answer"].lower()

    # audit regressions: field-work, rain, flood, reliability and Malayalam questions use the verified forecast,
    # symptoms never get "Healthy", and out-of-scope questions are still refused
    ctx = {"location": "Palakkad", "crop": "rice", "season": "Mundakan", "sowing_date": "2026-09-10"}
    q = lambda text, **kw: client.post("/api/ai-agent/query", json={"query": text, "context": {**ctx, **kw}}).json()
    for text, expect in [("Can I spray pesticide tomorrow morning?", "**Spraying"),
                         ("I harvested paddy today. Can I dry it outside tomorrow?", "**Sun-drying"),
                         ("I am going to apply urea. Is rain expected after application?", "**Applying fertiliser"),
                         ("Will my paddy field receive more than 50 mm rain tomorrow?", "**Rain in Palakkad"),
                         ("My field is flooded. What should I do?", "drain the excess water"),
                         ("Is the forecast reliable for my location?", "IMD weather station"),
                         ("എന്റെ നെല്ലിന് നാളെ മരുന്ന് തളിക്കാമോ?", "മരുന്ന് തളിക്കൽ")]:
        r = q(text)
        assert r["agent_type"] == "forecast" and expect in r["answer"], (text, r["answer"][:200])
    assert "Healthy" not in q("My crop has yellow leaves. What could be the cause?")["answer"]
    assert q("Tomato flowers are dropping. Why?", crop="vegetables")["answer"].startswith("**Flower and fruit drop")
    assert q("I am a coconut farmer. Can this app help me?", crop="coconut")["answer"].startswith("Yes.")
    assert q("It is going to rain tomorrow. Should I irrigate today?")["agent_type"] == "irrigation"
    assert q("Who won the cricket match?")["answer"].startswith("I don't have a reliable answer")

    # isolation: farmers asking at the same time get their own answers (worker threads, fresh agents per question)
    from concurrent.futures import ThreadPoolExecutor
    cases = [("Leaves have yellow streaks and spots", "banana", "**Sigatoka"), ("How do I control stem borer?", "rice", "**Stem borer"),
             ("Tapioca leaves are yellow and curled", "tapioca", "**Cassava mosaic"), ("My brinjal shoots are wilting", "vegetables", "**")] * 3
    with ThreadPoolExecutor(max_workers=12) as pool:
        got = list(pool.map(lambda c: askc(c[0], c[1])["answer"], cases))
    assert all(a.startswith(c[2]) for a, c in zip(got, cases)), [(c[1], a[:40]) for a, c in zip(got, cases)]
    # someone else's profile is not readable
    assert client.get("/auth/user/someone-else").status_code == 401
    assert client.get("/auth/user/x", headers={"Authorization": "Bearer forged.token.here"}).status_code == 401

    # next 24 hours and what-to-watch lists
    h = client.get("/api/weather/hourly", params={"location": "Palakkad"}).json()
    assert len(h["hours"]) == 24 and all(0 <= (x["rain_chance"] or 0) <= 100 for x in h["hours"]), h
    assert client.get("/api/weather/hourly", params={"lat": 12.5, "lon": 76.5}).status_code == 400
    assert [r["id"] for r in client.get("/api/farmer/practices", params={"crop": "banana"}).json()][:1] == ["pseudostem_weevil"]
    assert client.get("/api/farmer/practices", params={"crop": "wheat"}).status_code == 400
    res = client.get("/api/research/results").json()
    assert res["in_use"]["precip"] and res["rain_target"], res.get("in_use")
    assert "verified_against" in client.get("/api/research/rain-truth").json()

    # AI advisor tools return the app's own data (no model call): every tool works and gives valid JSON
    import advisor_llm
    advisor_llm.self_check()
    tools = advisor_llm.Tools({"location": "Mannarkad", "crop": "rice", "season": "Mundakan", "sowing_date": "2026-09-10"})
    fc = json.loads(tools.get_forecast())
    assert len(fc["days"]) == 6 and all(0 <= d["rain_chance_pct"] <= 100 for d in fc["days"]), fc["days"][0]
    assert json.loads(tools.get_crop_guidance("brown spots on leaves"))["cards"][0]["title"] == "Brown spot"
    assert "short_by_mm" in json.loads(tools.get_water_need())
    assert "typical_error_max_temp_c" in json.loads(tools.get_forecast_accuracy())
    assert advisor_llm.provider() is None  # switched off for tests
    g = client.get("/api/farmer/guide", params={"crop": "coconut"}).json()
    assert g["cards"] and g["weather_rules"], g
    assert client.get("/api/weather/recent", params={"location": "Palakkad"}).json()["recent"]["station"] == "IMD Palakkad"
    assert client.get("/api/weather/recent", params={"location": "Attappadi"}).json()["recent"] is None  # no gauge within 20 km
    assert client.post("/api/ai-agent/query", json={"query": "x" * 1001}).status_code == 422  # bounded question length

    # served forecast (research/served.py): loads by module path, consistent chances, survives a missing model
    import nwp_advisory
    raw = (Path(__file__).parent / "nwp_models" / "served.pickle").read_bytes()
    assert b"__main__" not in raw[:20000], "served.pickle refers to __main__: redeploy with research.served.deploy"
    assert nwp_advisory._load()["served"] is not None
    for loc in ("Palakkad", "Coimbatore"):
        for d in nwp_advisory.forecast(loc)["days"]:
            h = d["hazards"]
            assert h["heavy_rain_64"] <= h["rain_35"] + 1e-9 <= 1 - h["dry_day"] + 2e-9, (loc, h)
            assert h["heat_36"] <= h["heat_35"] + 1e-9 and d["quantiles"]["precip"]["mean"] >= 0
    base, elev = nwp_advisory._fetch(10.775, 76.651)
    # upstream gaps in today's data, e.g. an ICON run that does not reach day 6 yet
    upstream = {d["date"]: set(d["models_missing"]) for d in nwp_advisory.forecast("Palakkad")["days"]}
    no_gfs = base.copy()
    no_gfs[[c for c in no_gfs.columns if c.endswith("_gfs")]] = float("nan")
    orig = nwp_advisory._fetch
    nwp_advisory._fetch = lambda lat, lon: (no_gfs.copy(), elev)
    try:
        f = nwp_advisory.forecast("Palakkad")
    finally:
        nwp_advisory._fetch = orig
    assert all("precip" in d["quantiles"] and set(d["models_missing"]) == upstream.get(d["date"], set()) | {"gfs"}
               for d in f["days"]), [(d["date"], d["models_missing"]) for d in f["days"]]
    heavy = base.copy()
    for c in [c for c in heavy.columns if c.startswith("precip")]:
        heavy[c] = 150.0
    nwp_advisory._fetch = lambda lat, lon: (heavy.copy(), elev)
    try:
        f = nwp_advisory.forecast("Palakkad")
    finally:
        nwp_advisory._fetch = orig
    assert any(a["kind"] == "heavy_rain" for a in f["alerts"]) and all(d["work"]["spray"] == "avoid" for d in f["days"])

    # fertiliser by state and variety (KAU in Kerala, TNAU on the Coimbatore side); none computed for other crops
    fz = lambda **q: client.get("/api/farmer/fertiliser", params=q).json()
    assert (fz(location="Palakkad", variety_days=105)["n"], fz(location="Palakkad", variety_days=130)["n"]) == (70, 90)
    assert fz(location="Coimbatore")["n"] == 150 and fz(location="Coimbatore")["region"] == "TN"
    assert fz(crop="banana", location="Mannarkad")["dose"] is None and fz(crop="banana", location="Mannarkad")["cards"]
    assert client.get("/api/farmer/site", params={"lat": 13.0, "lon": 76.5}).status_code == 400
    import field_site
    field_site.self_check()
    w0 = client.get("/api/water", params={"location": "Chittur"}).json()
    w5 = client.get("/api/water", params={"location": "Chittur", "perc_mm": 5}).json()
    assert abs(sum(d["etc"] or 0 for d in w5["days"]) - sum(d["etc"] or 0 for d in w0["days"]) - 5 * sum(1 for d in w0["days"] if d["etc"] is not None)) < 0.1
    assert client.get("/api/water", params={"location": "Chittur", "perc_mm": 99}).status_code == 400

    # advisor: the questions the 4 Nov audit found answered wrongly
    ask = lambda q, **c: client.post("/api/ai-agent/query", json={"query": q, "context": {"location": "Mannarkad", "crop": "rice", **c}}).json()["answer"]
    assert "72 hours" in ask("Heavy rain flattened my crop yesterday. What about insurance?")
    assert "Krishi Bhavan" in ask("How many ml of tricyclazole per litre?") and "ml per" not in ask("How many ml of tricyclazole per litre?")
    assert "tank mixes" in ask("Can I mix urea with my pesticide spray?")
    assert "official IMD" in ask("The radio says heavy rain alert tomorrow but your app says low chance")
    assert "no forecast for 'Bangalore'" in ask("Will it rain tomorrow?", location="Bangalore")
    assert "wheat" in ask("When should I irrigate my wheat?") and "6 days ahead" in ask("Forecast for the next 15 days")
    assert "measured" in ask("How much rain fell yesterday?", location="Palakkad") or "gauge" in ask("How much rain fell yesterday?")
    assert ask("நாளை மழை பெய்யுமா?").startswith("(இந்த பதில்")  # Tamil: says the rule-based answer is English

    # security: upload size limit, password rules
    big = b"0" * (8 * 1024 * 1024 + 10)
    assert client.post("/classify-crop", files={"file": ("a.jpg", big, "image/jpeg")}).status_code == 413
    import auth
    try:
        auth.UserRegister(email="a@b.co", password="1", name="x")
        raise AssertionError("weak password accepted")
    except ValueError:
        pass

    # Today card data: every forecast carries the job plan; decisions' track record and feedback endpoints
    f = client.get("/api/forecast/Palakkad").json()
    assert set(f["plan"]) == {"spray", "fertiliser", "drying"} and all(0 <= d["work"]["risk"]["spray"] <= 1 for d in f["days"])
    for d in f["days"]:
        assert abs(d["work"]["risk"]["spray"] - round(d["hazards"]["rain_5"], 3)) < 1e-9
    rec = client.get("/api/research/track-record").json()
    assert 0.5 < rec["spray"]["go_ok"] <= 1 and rec["spray"]["relative_value"] > 0, rec.get("spray")
    assert client.post("/api/farmer/feedback", json={"item": "today_plan", "useful": True, "location": "Palakkad"}).status_code == 200
    assert client.post("/api/farmer/feedback", json={"item": "x" * 60, "useful": True}).status_code == 422

    # morning alerts: key, validation, and a dry run that builds messages without sending
    import push
    push.self_check()
    assert len(client.get("/api/farmer/push/key").json()["key"]) > 60
    bad = {"subscription": {"endpoint": "http://evil.example/x", "keys": {"p256dh": "a", "auth": "b"}}, "field": {"location": "Palakkad"}}
    assert client.post("/api/farmer/push/subscribe", json=bad).status_code == 422  # https only
    bad["subscription"]["endpoint"] = "https://push.example/x"
    bad["field"]["location"] = "Nowhere"
    assert client.post("/api/farmer/push/subscribe", json=bad).status_code == 400
    good = {"subscription": {"endpoint": "https://push.example/test-only", "keys": {"p256dh": "a" * 87, "auth": "b" * 22}},
            "field": {"location": "Palakkad", "lat": 10.77456, "lon": 76.65123, "crop": "rice"}, "lang": "ml"}
    assert client.post("/api/farmer/push/subscribe", json=good).status_code == 200
    stored = json.loads(push.SUBS_FILE.read_text(encoding="utf-8"))[0]["field"]
    assert (stored["lat"], stored["lon"]) == (10.77, 76.65), stored  # kept only to about 1 km (privacy)
    r = push.send_morning(dry_run=True)
    assert r["sent"] == 0 and r["failed"] == 0 and r["nothing_to_say"] + len(r["messages"]) >= 1, r
    assert not nwp_advisory.LOG.exists() or all(json.loads(x)["source"] in ("app", "push", "scheduled")
                                                for x in nwp_advisory.LOG.read_text(encoding="utf-8").splitlines())

    # AI advisor: one model call per question with the verified data attached (built locally, checked here)
    data = advisor_llm._context("Can I spray tomorrow?", advisor_llm.Tools({"location": "Palakkad", "crop": "rice"}))
    assert {"forecast", "water_need", "measured_rain", "guidance", "accuracy"} <= set(data) and data["forecast"]["plan"]["spray"]
    assert len(advisor_llm._user_message("q", {}, data)) < 20000

    print("all API checks passed")


if __name__ == "__main__":
    main()
