"""How close are ERA5 and ERA5-Land to the IMD stations on the stations' own windows (Tmax to 17:30 IST, Tmin to
08:30 IST, rain 08:30-08:30)? Open-Meteo archive (six requests), 2024-03-01..2026-10-28, the three station locations.
Run from the repository root:  python -B docs/audit/analysis/reanalysis_vs_station.py   (writes reanalysis_vs_station.json)
"""
import datetime as dt
import json
import sys
from pathlib import Path
import time

import numpy as np
import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).with_suffix(".json")
sys.path.insert(0, str(REPO))
from research.config import STATIONS, locations  # noqa: E402
from research.verify import windows as W  # noqa: E402

URL = "https://archive-api.open-meteo.com/v1/archive"
H = {"User-Agent": "CropCast-research/1.0 (reanalysis vs station check)"}
pairs = pd.read_csv(f"{REPO}/research/datasets/paper_v1/pairs.csv.gz", parse_dates=["date"])
st = pairs[(pairs.lead == 1) & pairs.location.isin(list(STATIONS))][["location", "date", "stn_tmax", "stn_tmin", "stn_precip"]]
out = {}
for loc in [r for r in locations().itertuples() if r.location in STATIONS]:
    for model in ("era5", "era5_land"):
        p = {"latitude": loc.latitude, "longitude": loc.longitude, "start_date": "2024-02-28", "end_date": "2026-10-29",
             "hourly": "temperature_2m,precipitation", "models": model, "timezone": "GMT"}
        j = requests.get(URL, params=p, headers=H, timeout=180).json()
        h = j["hourly"]
        times = W.to_utc(h["time"], 0)
        rows = W.derive(times, {"temperature_2m": h["temperature_2m"], "precipitation": h["precipitation"]},
                        ("TMAX_SYNOP12", "TMIN_SYNOP03", "RAIN_0830"))
        d = pd.DataFrame([(r[0], pd.Timestamp(r[2]), r[5]) for r in rows], columns=["var", "date", "value"])
        d = d.pivot_table(index="date", columns="var", values="value").reset_index()
        m = st[st.location == loc.location].merge(d, on="date", how="inner")
        res = {"cell": [j.get("latitude"), j.get("longitude"), j.get("elevation")]}
        for v in ("tmax", "tmin", "precip"):
            if v not in m:
                res[v] = None
                continue
            k = m[f"stn_{v}"].notna() & m[v].notna()
            a, b = m.loc[k, v].values, m.loc[k, f"stn_{v}"].values
            res[v] = {"n": int(k.sum()), "bias": round(float((a - b).mean()), 2), "mae": round(float(np.abs(a - b).mean()), 2),
                      "r": round(float(np.corrcoef(a, b)[0, 1]), 3)}
            if v == "precip":
                wet_s, wet_m = b >= 2.5, a >= 2.5
                res[v]["rain_days_station"] = int(wet_s.sum())
                res[v]["rain_day_hit_rate"] = round(float((wet_m & wet_s).sum() / wet_s.sum()), 2)
                res[v]["rain_day_false_alarm_ratio"] = round(float((wet_m & ~wet_s).sum() / max(wet_m.sum(), 1)), 2)
        out[f"{loc.location} {model}"] = res
        print(loc.location, model, {v: res[v] for v in ("tmax", "tmin", "precip")}, "cell", res["cell"], flush=True)
        time.sleep(1)
json.dump(out, open(OUT, "w"), indent=1)
