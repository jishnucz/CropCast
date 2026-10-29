"""End-to-end API checks against live Open-Meteo data. Run from backend/: python test_api.py

Uses FastAPI's TestClient without the startup event, so the heavy image models are not loaded.
"""
import math

from fastapi.testclient import TestClient

import app as backend

client = TestClient(backend.app)


def check_forecast(f):
    assert 1 <= len(f["days"]) <= 6, len(f["days"])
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


def main():
    locs = client.get("/api/locations").json()
    assert len(locs) == 12 and "Palakkad" in locs, locs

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

    d = client.get("/api/forecast/district").json()
    assert len(d) == 12 and sum("error" in x for x in d) == 0, [x for x in d if "error" in x]

    res = client.get("/api/research/results").json()
    assert set(res["best_method"]) == {"tmax", "tmin", "precip"}
    assert res["data"]["leads"] == [1, 2, 3, 4, 5, 6]

    w = client.get("/api/weather/current/Chittur").json()
    assert w["success"] and -5 < w["temperature"] < 50, w

    assert set(f["hazard_methods"]) == set(backend.nwp_advisory.EVENTS), f["hazard_methods"]

    cal = client.get("/api/calendar", params={"season": "Mundakan"}).json()
    assert [s["stage"] for s in cal["stages"]][0] == "Germination" and cal["stages"][-1]["end_day"] > 90, cal
    assert client.get("/api/calendar", params={"season": "Summer"}).status_code == 400

    wb = client.get("/api/water", params={"location": "Pattambi", "season": "Mundakan", "sowing_date": "2026-10-01"}).json()
    for day in wb["days"]:
        if day["etc"] is not None:
            assert day["etc"] == round(day["et0"] * day["kc"], 2) and day["deficit"] >= 0, day

    if (backend.RESULTS_FILE.parent / "experiments.json").exists():
        x = client.get("/api/research/experiments").json()
        assert set(x["hazards"]) == set(backend.nwp_advisory.EVENTS)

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

    print("all API checks passed")


if __name__ == "__main__":
    main()
