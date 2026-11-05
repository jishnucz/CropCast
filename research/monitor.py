"""Prospective (real-time) verification: forecasts logged when they were issued (backend/live_log.jsonl, one per
location per day from the scheduled update, plus app requests) are scored once the truth exists:
- ERA5 at the location (~5-day lag), and
- the IMD synoptic station at the station locations (Ogimet SYNOP, 1-2 day lag).
Nothing here was available when the forecast was made, so this is the cleanest test the study has.

Usage: python -m research.monitor          Writes research/results/live_verification.json
"""
import json

import numpy as np
import pandas as pd
import requests

from . import metrics as M
from .config import QUANTILES, REPO, RESULTS, STATIONS, locations

LOG = REPO / "backend" / "live_log.jsonl"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
LV = np.array(QUANTILES)


def read_log():
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:  # a line torn by concurrent writes before the backend locked its log
            continue
        if rec.get("source") == "shadow":  # shadow models log no raw inputs; research/verify scores them
            continue
        for d in rec["days"]:
            for v, q in d["quantiles"].items():
                # rain is scored only when the line says it is the 08:30-08:30 window, the window of the gauges and of
                # the ERA5 sums below (lines from before 2026-11-04 do not record their window)
                if v == "precip" and rec.get("rain_window") != "0830":
                    continue
                raw = [x for x in d["raw"][v].values() if x is not None]
                rows.append({"location": rec["location"], "issued": rec["issued"], "date": d["date"], "lead": d["lead"],
                             "var": v, "p50": q["p50"], "p05": q["p05"], "p95": q["p95"], "raw_mean": np.mean(raw),
                             "raw": raw, "q19": d.get("q19", {}).get(v),
                             "scheduled": rec.get("source") == "scheduled", "methods": json.dumps(rec.get("methods"))})
    fc = pd.DataFrame(rows)
    # the record is the scheduled issue only (one per location and day, made whether or not anyone opened the app); app
    # requests are not a systematic sample. Two scheduled issues on one day: the first is kept (audit M 2).
    fc = fc[fc.scheduled]
    return fc.drop_duplicates(["location", "issued", "date", "var"])


def era5(fc):
    locs, obs = locations().set_index("location"), []
    for loc, g in fc.groupby("location"):
        if loc not in locs.index:
            continue
        where = dict(latitude=locs.loc[loc, "latitude"], longitude=locs.loc[loc, "longitude"], models="era5")
        r = requests.get(ARCHIVE, timeout=60, params=where | dict(
            start_date=g.date.min(), end_date=g.date.max(), daily="temperature_2m_max,temperature_2m_min",
            timezone="Asia/Kolkata"))  # IST days, as the temperature model is trained
        # rain: hourly ERA5 summed over the same 08:30-08:30 IST window as the forecast (not the calendar day)
        end = (pd.Timestamp(g.date.max()) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        rh = requests.get(ARCHIVE, timeout=60, params=where | dict(start_date=g.date.min(), end_date=end,
                                                                     hourly="precipitation", timezone="GMT"))
        if r.status_code != 200 or "daily" not in (r.json() if "json" in r.headers.get("content-type", "") else {}):
            print(f"ERA5 not available for {loc} {g.date.min()}..{g.date.max()}: {r.text[:120]}")
            continue
        j = r.json()["daily"]
        o = pd.DataFrame({"date": j["time"], "tmax": j["temperature_2m_max"], "tmin": j["temperature_2m_min"]})
        if rh.status_code == 200 and "hourly" in rh.json():
            from .fetch import rain_0830
            p = rain_0830(pd.DataFrame(rh.json()["hourly"]), "precipitation")
            o = o.merge(pd.DataFrame({"date": p.index.strftime("%Y-%m-%d"), "precip": p.values}), on="date", how="left")
        obs.append(o.melt("date", var_name="var", value_name="obs").assign(location=loc))
    return pd.concat(obs) if obs else pd.DataFrame(columns=["date", "var", "obs", "location"])


def station():
    from .dataset import stations
    s = stations()
    s["date"] = pd.to_datetime(s.date).dt.strftime("%Y-%m-%d")
    return s.melt(["location", "date"], [c for c in s.columns if c.startswith("stn_")], "var", "obs") \
        .assign(var=lambda d: d["var"].str[4:]).dropna(subset=["obs"])


def score(df):
    out = {"n": int(len(df)), "n_issue_days": int(df.issued.nunique()), "by_var": {}}
    for v, g in df.groupby("var"):
        y = g.obs.values
        r = {"n": int(len(g)), "mae_postprocessed": float((g.p50 - y).abs().mean()),
             "mae_raw_mean": float((g.raw_mean - y).abs().mean()),
             "coverage90": float(((y >= g.p05) & (y <= g.p95)).mean())}
        full = g.q19.notna().values
        if full.sum() >= 10:  # CRPS from all 19 quantiles (logged since 2026-11-03), raw ensemble for reference
            q = np.array(g.q19[full].tolist())
            rq = np.quantile(np.array(g.raw[full].tolist()), LV, axis=1).T
            r |= {"n_crps": int(full.sum()), "crps_postprocessed": float(M.qs_crps(y[full], q, LV).mean()),
                  "crps_raw_ensemble": float(M.qs_crps(y[full], rq, LV).mean())}
        r["by_lead"] = {int(L): {"n": int(len(h)), "mae_postprocessed": float((h.p50 - h.obs).abs().mean()),
                                 "mae_raw_mean": float((h.raw_mean - h.obs).abs().mean())} for L, h in g.groupby("lead")}
        out["by_var"][v] = r
    return out


def main():
    if not LOG.exists():
        print("no live forecasts logged yet")
        return
    fc = read_log()
    if fc.empty:
        print("no scheduled forecasts logged yet")
        return
    ready = (pd.Timestamp.today().normalize() - pd.Timedelta(days=6)).strftime("%Y-%m-%d")  # ERA5 lags ~5 days
    out = {"note": "Scheduled 07:00 issues only. Temperature: IST-day forecast vs SYNOP 17:30/08:30 IST readings "
                   "(approximately aligned windows, audit M 3.2); rain: 08:30-08:30 IST on both sides.",
           "first_issue": fc.issued.min(), "last_issue": fc.issued.max(),
           "issue_days_logged": int(fc.issued.nunique()), "scheduled_issue_days": int(fc.issued.nunique()),
           "record_start": {loc: g.issued.min() for loc, g in fc.groupby("location")}}
    e = fc[fc.date <= ready]
    if len(e):
        out["vs_era5"] = score(e.merge(era5(e), on=["location", "date", "var"]).dropna(subset=["obs"]))
    s = fc[fc.location.isin(list(STATIONS))]
    if len(s):
        m = s.merge(station(), on=["location", "date", "var"])
        if len(m):
            out["vs_station"] = score(m) | {"by_station": {loc: score(g) for loc, g in m.groupby("location")}}
    RESULTS.mkdir(exist_ok=True)
    json.dump(out, open(RESULTS / "live_verification.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if not isinstance(v, dict)}, indent=1))


if __name__ == "__main__":
    main()
