"""The served forecast on the clean 2026 hold-out at the three IMD stations, month by month, in plain terms (share of
forecasts within 1 and 2 degC, 80% range held, rain days caught). EMOS trained before 2026; temperature with the
station map fitted on pre-2026 out-of-sample PITs, as research/served.py. Read-only; frozen paper data.
Run from the repository root:  python -B docs/audit/analysis/holdout_by_month.py   (writes holdout_by_month.json)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).with_suffix(".json")
sys.path.insert(0, str(REPO))
from research.config import HOLDOUT, STATIONS  # noqa: E402
from research.emos import EMOS  # noqa: E402
from research.evaluate import fit_frame, folds  # noqa: E402
from research.served import L99, PitMap, _forecast_arrays, pit, season_of, station_rows  # noqa: E402

df = pd.read_csv(f"{REPO}/research/datasets/paper_v1/pairs.csv.gz", parse_dates=["date"]).reset_index(drop=True)
out = {}
for v in ("tmax", "tmin", "precip"):
    rows = station_rows(df, v)
    y, season = rows[f"stn_{v}"].values, season_of(rows.date)
    hold = ((rows.date >= HOLDOUT[0]) & (rows.date <= HOLDOUT[1])).values
    g = None
    if v != "precip":  # the map from pre-2026 out-of-sample PITs (blocked CV), as served.evaluate
        mu, sd = np.full(len(rows), np.nan), np.full(len(rows), np.nan)
        for _, tr, te in folds(df.date):
            t = rows.index.isin(df.index[te]) & ~hold
            if t.any():
                mu[t], sd[t] = EMOS(v).fit(fit_frame(df[tr], v)).params(rows[t])
        ok = ~np.isnan(mu)
        g = PitMap().fit(pit(v, mu[ok], sd[ok], y[ok], np.random.default_rng(0)), season[ok])
    m = EMOS(v).fit(fit_frame(df[df.date < HOLDOUT[0]], v))
    mh, sh = m.params(rows[hold])
    q = _forecast_arrays(v, mh, sh, season[hold], g)[0]
    r = rows[hold].assign(y=y[hold], med=q[:, 49], lo=q[:, 9], hi=q[:, 89], month=rows[hold].date.dt.strftime("%Y-%m"))
    if v == "precip":
        r["p_rain"] = [1 - np.interp(2.5, qq, L99, left=0.0, right=1.0) for qq in q]
        r["wet"], r["said_wet"] = r.y >= 2.5, r.p_rain >= 0.5
    res = {}
    for key, s in list(r.groupby("month")) + [("Jan-Oct 2026", r)]:
        e = s.med - s.y
        x = {"n": int(len(s)), "mae": round(float(e.abs().mean()), 2), "bias": round(float(e.mean()), 2),
             "in80": round(float(((s.y >= s.lo) & (s.y <= s.hi)).mean()), 2)}
        if v == "precip":
            x |= {"rain_days": int(s.wet.sum()), "caught": round(float((s.wet & s.said_wet).sum() / max(s.wet.sum(), 1)), 2),
                  "false_alarm_ratio": round(float((~s.wet & s.said_wet).sum() / max(s.said_wet.sum(), 1)), 2)}
        else:
            x |= {"within_1C": round(float((e.abs() <= 1).mean()), 2), "within_2C": round(float((e.abs() <= 2).mean()), 2)}
        res[key] = x
    out[v] = res
    print(v)
    for k, x in res.items():
        print("  ", k, x)
json.dump(out, open(OUT, "w"), indent=1)
