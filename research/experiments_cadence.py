"""Does refitting the served EMOS more often help? (docs/audit/O_continuous_learning.md section 3.3)

Frozen data (research/datasets/paper_v1), test period 2026-01-01 to 2026-10-28 at the three IMD stations, uncalibrated
EMOS on all three models, 99-level CRPS (as research/results/served.json). Every arm trains only on data up to 7 days
before each refit date. Arms: static (one fit before 2026), quarterly, monthly and weekly expanding windows, a 365-day
sliding window and a seasonal window (+-45 days of day of year, all years), both refitted monthly. Each arm is compared
with the static one (paired daily CRPS difference, Diebold-Mariano with Newey-West lag 7, Holm over the arms).
Rain is not tested: it learns IMD gridded rain, which ends 2025-12-30, so every arm would be the same model.

Usage: python -m research.experiments_cadence    Writes research/results/runs/cadence.json
"""
import json
import time

import numpy as np
import pandas as pd

from . import metrics as M
from .config import HOLDOUT, REPO, RESULTS, STATIONS
from .emos import EMOS, ppf
from .paper_tables import holm
from .served import L99

DATA = REPO / "research" / "datasets" / "paper_v1" / "pairs.csv.gz"
START, END, GAP = pd.Timestamp(HOLDOUT[0]), pd.Timestamp(HOLDOUT[1]), pd.Timedelta(days=7)
ARMS = {"static": ("static", None, False), "quarterly": ("QS", None, False), "monthly": ("MS", None, False),
        "weekly": ("7D", None, False), "sliding_365d": ("MS", 365, False), "seasonal_45d": ("MS", None, True)}


def run_arm(df, test, v, freq, window, seasonal):
    dates = [START] if freq == "static" else list(pd.date_range(START, END, freq=freq))
    q = np.full((len(test), len(L99)), np.nan)
    for i, d in enumerate(dates):
        nxt = dates[i + 1] if i + 1 < len(dates) else END + pd.Timedelta(days=1)
        rows = ((test.date >= d) & (test.date < nxt)).values
        if not rows.any():
            continue
        tr = df[df.date < d - GAP]
        if window:
            tr = tr[tr.date >= d - GAP - pd.Timedelta(days=window)]
        if seasonal:  # rows within 45 days (day of year, any year) of the period being forecast
            centre = test.date[rows].dt.dayofyear.median()
            dist = np.abs(((tr.date.dt.dayofyear - centre + 182) % 365) - 182)
            tr = tr[dist <= 45 + 15]
        mu, sd = EMOS(v).fit(tr).params(test[rows])
        q[rows] = ppf(v, mu[:, None], sd[:, None], L99[None, :])
    return M.qs_crps(test[f"stn_{v}"].values, q, L99), len(dates)


def main():
    t0 = time.time()
    df = pd.read_csv(DATA, parse_dates=["date"])
    out = {"note": __doc__.split("Usage")[0].strip(), "data": str(DATA.relative_to(REPO)).replace("\\", "/"),
           "period": [str(START.date()), str(END.date())], "variables": {}}
    for v in ("tmax", "tmin"):
        test = df[(df.date >= START) & (df.date <= END) & df.location.isin(list(STATIONS)) & df[f"stn_{v}"].notna()].reset_index(drop=True)
        crps, refits = {}, {}
        for name, (freq, window, seasonal) in ARMS.items():
            crps[name], refits[name] = run_arm(df, test, v, freq, window, seasonal)
            print(f"{v} {name}: CRPS {crps[name].mean():.4f} ({refits[name]} fits, {time.time() - t0:.0f}s)", flush=True)
        res = {name: {"crps": float(c.mean()), "refits": refits[name]} for name, c in crps.items()}
        p = {}
        for name in ARMS:
            if name == "static":
                continue
            d = pd.Series(crps[name] - crps["static"]).groupby(test.date.values).mean()
            lo, hi = M.block_bootstrap_ci(d.values)
            res[name] |= {"minus_static": float(d.mean()), "ci95": [float(lo), float(hi)],
                          "dm_p": float(M.diebold_mariano(d.values)[1]), "n_days": int(len(d))}
            p[name] = res[name]["dm_p"]
        for name, h in holm(p).items():
            res[name]["holm_p"] = h
        out["variables"][v] = {"rows": int(len(test)), "arms": res}
    out["runtime_s"] = round(time.time() - t0)
    f = RESULTS / "runs" / "cadence.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for v, r in out["variables"].items():
        for name, a in r["arms"].items():
            extra = "" if name == "static" else f"  minus static {a['minus_static']:+.4f} ({a['ci95'][0]:+.4f}, {a['ci95'][1]:+.4f}) Holm p {a['holm_p']:.3f}"
            print(f"{v:5} {name:13} CRPS {a['crps']:.4f}{extra}")


if __name__ == "__main__":
    main()
