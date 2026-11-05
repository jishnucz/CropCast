"""Leakage check for the AIFS gain in research/results/runs/more_models.json: a real forecast loses skill with lead time.
Per lead (2025-02..2026-10, station rows with every model present): each model's correlation of anomalies (station
monthly mean removed) with the station, whether AIFS's lead-1 and lead-2 forecasts of a day differ, and the 2026
hold-out CRPS gain of station EMOS + AIFS by lead. Read-only.
Run from the repository root:  python -B docs/audit/analysis/aifs_lead_check.py   (writes aifs_lead_check.json)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).with_suffix(".json")
sys.path.insert(0, str(REPO))
res = {}
import research.experiments_more_models as X  # noqa: E402
from research.config import HOLDOUT  # noqa: E402

df = X.frame()
models = ["gfs", "ecmwf", "icon", "jma", "gem", "aifs", "ukmo"]
for v in ("tmax", "precip"):
    d = df.copy()
    if v == "precip":
        for m in models:
            d[f"precip_{m}"] = d[f"precip0830_{m}"]
    d = d[d[f"stn_{v}"].notna() & d[[f"{v}_{m}" for m in models]].notna().all(axis=1)].reset_index(drop=True)
    # anomalies: remove each station's monthly mean so the seasonal cycle does not dominate the correlation
    key = [d.location, d.date.dt.month]
    y = d[f"stn_{v}"] - d.groupby(key)[f"stn_{v}"].transform("mean")
    print(f"\n{v}: correlation of anomalies with the station, by lead ({len(d)} rows)")
    print("lead " + " ".join(f"{m:>6}" for m in models))
    for L in range(1, 7):
        k = (d.lead == L).values
        cs = []
        for m in models:
            a = d[f"{v}_{m}"] - d.groupby(key)[f"{v}_{m}"].transform("mean")
            cs.append(np.corrcoef(a[k], y[k])[0, 1])
        print(f"{L:>4} " + " ".join(f"{c:6.3f}" for c in cs))
        res.setdefault(v, {}).setdefault("anomaly_correlation", {})[L] = dict(zip(models, [round(float(c), 3) for c in cs]))
    if v == "tmax":
        # the same valid day forecast at lead 1 and lead 2 must come from different runs: they should differ
        w = d.pivot_table(index=["location", "date"], columns="lead", values="tmax_aifs")
        print("AIFS: share of valid days where the lead-1 and lead-2 forecasts are identical:",
              round(float((w[1] == w[2]).mean()), 3), "; mean |lead1 - lead2|:", round(float((w[1] - w[2]).abs().mean()), 2))
        res[v]["aifs_lead1_eq_lead2_share"] = round(float((w[1] == w[2]).mean()), 3)
        res[v]["aifs_mean_abs_lead1_minus_lead2"] = round(float((w[1] - w[2]).abs().mean()), 2)
        hold = (d.date >= HOLDOUT[0]).values & (d.date <= HOLDOUT[1]).values
        tr = (d.date < HOLDOUT[0]).values
        y2 = d[f"stn_{v}"].values
        base = X.station_emos(d, v, X.BASE, tr, hold)
        plus = X.station_emos(d, v, X.BASE + ["aifs"], tr, hold)
        print("2026 hold-out CRPS by lead: base -> + AIFS")
        for L in range(1, 7):
            k = hold & (d.lead.values == L) & ~np.isnan(base[:, 0]) & ~np.isnan(plus[:, 0])
            cb, cp = X.crps(v, y2[k], base[k, 0], base[k, 1]).mean(), X.crps(v, y2[k], plus[k, 0], plus[k, 1]).mean()
            print(f"  lead {L}: {cb:.3f} -> {cp:.3f} ({cp - cb:+.3f})")
            res[v].setdefault("holdout_2026_crps_base_to_plus_aifs", {})[L] = [round(float(cb), 3), round(float(cp), 3)]

json.dump(res, open(OUT, "w"), indent=1)
