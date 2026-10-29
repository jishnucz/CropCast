"""Verify live forecasts logged by backend/nwp_advisory.py against ERA5 once it is available (~5-day lag).

Usage: python -m research.monitor
Writes research/results/live_verification.json.
"""
import json

import numpy as np
import pandas as pd
import requests

from .config import REPO, RESULTS, locations

LOG = REPO / "backend" / "live_log.jsonl"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"


def main():
    if not LOG.exists():
        print("no live forecasts logged yet")
        return
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        for d in rec["days"]:
            for v, q in d["quantiles"].items():
                raw = [x for x in d["raw"][v].values() if x is not None]
                rows.append({"location": rec["location"], "issued": rec["issued"], "date": d["date"], "lead": d["lead"],
                             "var": v, "p50": q["p50"], "p05": q["p05"], "p95": q["p95"], "raw_mean": np.mean(raw)})
    fc = pd.DataFrame(rows).drop_duplicates(["location", "issued", "date", "var"])
    locs = locations().set_index("location")
    obs = []
    for loc, g in fc.groupby("location"):
        j = requests.get(ARCHIVE, timeout=60, params=dict(
            latitude=locs.loc[loc, "latitude"], longitude=locs.loc[loc, "longitude"], start_date=g.date.min(),
            end_date=g.date.max(), daily="temperature_2m_max,temperature_2m_min,precipitation_sum", models="era5",
            timezone="Asia/Kolkata")).json()["daily"]
        o = pd.DataFrame({"date": j["time"], "tmax": j["temperature_2m_max"], "tmin": j["temperature_2m_min"],
                          "precip": j["precipitation_sum"]}).melt("date", var_name="var", value_name="obs")
        obs.append(o.assign(location=loc))
    df = fc.merge(pd.concat(obs), on=["location", "date", "var"]).dropna(subset=["obs"])
    out = {"n_verified": int(len(df)), "first_issue": fc.issued.min(), "last_issue": fc.issued.max(), "by_var": {}}
    for v, g in df.groupby("var"):
        out["by_var"][v] = {"mae_postprocessed": float((g.p50 - g.obs).abs().mean()),
                            "mae_raw_mean": float((g.raw_mean - g.obs).abs().mean()),
                            "coverage90": float(((g.obs >= g.p05) & (g.obs <= g.p95)).mean()), "n": int(len(g))}
    RESULTS.mkdir(exist_ok=True)
    json.dump(out, open(RESULTS / "live_verification.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
