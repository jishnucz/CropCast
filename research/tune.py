"""Pick LightGBM settings on an inner split inside 2025 only (train Jan-Sep, validate Oct-Dec).

Usage: python -m research.tune
The chosen configuration is written to research/results/tuning.json and read by evaluate.py.
"""
import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import metrics as M
from .config import PROCESSED, QUANTILES, RESULTS, VARS
from .evaluate import STATIC, features

LV = np.array(QUANTILES)
CANDIDATES = {
    "baseline": dict(n_estimators=250, learning_rate=0.05, num_leaves=15, min_child_samples=50),
    "regularised": dict(n_estimators=300, learning_rate=0.03, num_leaves=7, min_child_samples=300),
    "strong": dict(n_estimators=400, learning_rate=0.02, num_leaves=4, min_child_samples=800),
}
COMMON = dict(subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)


def main():
    df = pd.read_csv(PROCESSED / "pairs.csv.gz", parse_dates=["date"])
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    tr = df[(df.date >= "2025-01-01") & (df.date < "2025-09-24")]   # 7-day buffer before validation
    va = df[(df.date >= "2025-10-01") & (df.date < "2026-01-01")]
    out = {}
    for name, p in CANDIDATES.items():
        for drop_xy in (False, True):
            key = f"{name}{'_noxy' if drop_xy else ''}"
            scores = []
            for v in VARS:
                Xtr, Xva = features(tr, v), features(va, v)
                if drop_xy:
                    Xtr, Xva = Xtr.drop(columns=["latitude", "longitude"]), Xva.drop(columns=["latitude", "longitude"])
                q = np.sort(np.column_stack([
                    lgb.LGBMRegressor(objective="quantile", alpha=a, **p, **COMMON).fit(Xtr, tr[f"obs_{v}"]).predict(Xva)
                    for a in LV]), axis=1)
                y = va[f"obs_{v}"].values
                scores.append({"var": v, "crps": float(M.qs_crps(y, q, LV).mean()),
                               "coverage90": float(((y >= q[:, 0]) & (y <= q[:, -1])).mean())})
            out[key] = {"params": p, "drop_latlon": drop_xy, "scores": scores}
            print(key, [(s["var"], round(s["crps"], 3), round(s["coverage90"], 2)) for s in scores], flush=True)
    # rank by mean CRPS relative to the baseline, per variable, so rain does not dominate
    base = {s["var"]: s["crps"] for s in out["baseline"]["scores"]}
    best = min(out, key=lambda k: np.mean([s["crps"] / base[s["var"]] for s in out[k]["scores"]]))
    RESULTS.mkdir(exist_ok=True)
    json.dump({"chosen": best, "candidates": out, "split": "train 2025-01-01..2025-09-23, validate 2025-10..12"},
              open(RESULTS / "tuning.json", "w"), indent=1)
    print("chosen:", best)


if __name__ == "__main__":
    main()
