"""More forecast models as predictors: does station-specific EMOS improve when JMA GSM and Canada's GEM (archived
since 2024), and ECMWF's AI model AIFS and the UK Met Office global model (archived since 2025), join GFS, ECMWF IFS
and ICON? Scored at the three IMD stations like research/experiments_extensions.py (blocked cross-validation and the
clean 2026 hold-out, trained before 2026), each comparison on identical rows.

The forecasts come from the same Open-Meteo Previous Runs archive and the same code as the paper's three models
(research.fetch.fetch_forecasts and fetch_rain0830), so their lead times and windows match; they are stored apart in
research/data/raw/extra_models/ (gitignored) and only for the three station locations.

Usage: python -m research.experiments_more_models fetch    about 120 requests, a few minutes
       python -m research.experiments_more_models          writes research/results/runs/more_models.json
"""
import datetime as dt
import json
import sys
import time

import numpy as np
import pandas as pd

from . import fetch as F
from . import metrics as M
from .config import HOLDOUT, RAW, REPO, RESULTS, STATIONS, locations
from .emos import EMOS, _crps_gauss, ppf
from .evaluate import folds
from .served import L99

DATA = REPO / "research" / "datasets" / "paper_v1" / "pairs.csv.gz"
EXTRA = RAW / "extra_models"
GROUPS = {"since_2024": (["jma_gsm", "gem_global"], "2024-03-01"),
          "since_2025": (["ecmwf_aifs025_single", "ukmo_global_deterministic_10km"], "2025-01-01")}
SHORT = {"jma_gsm": "jma", "gem_global": "gem", "ecmwf_aifs025_single": "aifs", "ukmo_global_deterministic_10km": "ukmo"}
BASE = ["gfs", "ecmwf", "icon"]
SETS = {"3 models (served)": BASE, "+ JMA, GEM": BASE + ["jma", "gem"],
        "+ JMA, GEM, AIFS, UKMO": BASE + ["jma", "gem", "aifs", "ukmo"], "+ AIFS": BASE + ["aifs"]}
MIN_ROWS = 200


def fetch(end="2026-10-29"):
    """The extra models at the three station locations, through the paper data's last day."""
    locs = [r for r in locations().itertuples() if r.location in STATIONS]
    saved = dict(RAW=F.RAW, NWP_MODELS=F.NWP_MODELS, FORECAST_START=F.FORECAST_START)
    try:
        for group, (models, start) in GROUPS.items():
            F.RAW, F.NWP_MODELS, F.FORECAST_START = EXTRA / group, models, start
            F.RAW.mkdir(parents=True, exist_ok=True)
            for loc in locs:
                t0 = time.time()
                n = F.fetch_forecasts(loc, end) + F.fetch_rain0830(loc, end)
                print(f"{group} {loc.location}: {n} rows ({time.time() - t0:.0f} s)", flush=True)
    finally:
        F.RAW, F.NWP_MODELS, F.FORECAST_START = saved["RAW"], saved["NWP_MODELS"], saved["FORECAST_START"]


def frame():
    """Paper pairs at the stations with the extra models' columns (tmax_<m>, tmin_<m>, precip_<m>, precip0830_<m>)."""
    df = pd.read_csv(DATA, parse_dates=["date"])
    df = df[df.location.isin(list(STATIONS))]
    for group in GROUPS:
        for kind in ("fc", "fc0830"):
            parts = [pd.read_csv(f, parse_dates=["date"]) for f in sorted((EXTRA / group).glob(f"{kind}_*.csv"))]
            if not parts:
                continue
            x = pd.concat(parts)
            x["model"] = x.model.map(SHORT)
            vals = ["tmax", "tmin", "precip"] if kind == "fc" else ["precip0830"]
            w = x.pivot_table(index=["location", "date", "lead"], columns="model", values=vals)
            w.columns = [f"{v}_{m}" for v, m in w.columns]
            df = df.merge(w.reset_index(), on=["location", "date", "lead"], how="left")
    return df.reset_index(drop=True)


def station_emos(rows, v, sources, train, test):
    """Station-specific EMOS (as research/experiments_extensions.py) fitted on `train` rows, applied to `test` rows."""
    out = np.full((len(rows), 2), np.nan)
    loc = rows.location.values
    for s in STATIONS:
        a, b = train & (loc == s), test & (loc == s)
        if a.sum() >= MIN_ROWS and b.any():
            fit = rows[a].assign(**{f"obs_{v}": rows[a][f"stn_{v}"]})
            out[b, 0], out[b, 1] = EMOS(v, sources).fit(fit).params(rows[b])
    return out


def crps(v, y, mu, sd):
    if v == "precip":
        return M.qs_crps(y, ppf(v, mu[:, None], sd[:, None], L99[None, :]), L99)
    return _crps_gauss(y, mu, sd)


def run_variable(df, v):
    d = df.copy()
    if v == "precip":  # the served rain model reads the 08:30 window, for every model
        ms = sorted({m for cols in SETS.values() for m in cols})
        for m in ms:
            d[f"precip_{m}"] = d.get(f"precip0830_{m}")
    d = d[d[f"stn_{v}"].notna()].reset_index(drop=True)
    y, dates = d[f"stn_{v}"].values, d.date.values
    hold = (d.date >= HOLDOUT[0]).values & (d.date <= HOLDOUT[1]).values
    res = {}
    for period in ("cv", "holdout_2026"):
        res[period] = {}
        for name, sources in SETS.items():
            if name == SETS_BASE:
                continue
            need = [f"{v}_{m}" for m in sources]
            if not set(need) <= set(d.columns):  # a model not fetched
                res[period][name] = {"n": 0, "note": "not fetched"}
                continue
            ok = d[need].notna().all(axis=1).values
            pair = {}
            for label, src in ((SETS_BASE, BASE), (name, sources)):
                c = np.full(len(d), np.nan)
                if period == "cv":
                    for _, tr, te in folds(d.date):
                        p = station_emos(d, v, src, tr & ok, te & ok)
                        k = te & ok & ~np.isnan(p[:, 0])
                        c[k] = crps(v, y[k], p[k, 0], p[k, 1])
                else:
                    p = station_emos(d, v, src, (d.date < HOLDOUT[0]).values & ok, hold & ok)
                    k = hold & ok & ~np.isnan(p[:, 0])
                    c[k] = crps(v, y[k], p[k, 0], p[k, 1])
                pair[label] = c
            k = ~np.isnan(pair[SETS_BASE]) & ~np.isnan(pair[name])
            if k.sum() < 300:
                res[period][name] = {"n": int(k.sum()), "note": "too few rows"}
                continue
            diff = pd.Series(pair[name][k] - pair[SETS_BASE][k]).groupby(dates[k]).mean()
            lo, hi = M.block_bootstrap_ci(diff.values)
            res[period][name] = {"n": int(k.sum()), "days": int(len(diff)), "first_day": str(pd.Timestamp(dates[k].min()).date()),
                                 "crps_3_models": float(pair[SETS_BASE][k].mean()), "crps": float(pair[name][k].mean()),
                                 "mean_diff": float(diff.mean()), "ci95": [float(lo), float(hi)],
                                 "dm_p": float(M.diebold_mariano(diff.values)[1])}
    # raw accuracy of each model at the stations (mean absolute error, leads 1 and 5), on rows where all models exist
    allm = sorted({m for cols in SETS.values() for m in cols if f"{v}_{m}" in d})
    ok = d[[f"{v}_{m}" for m in allm]].notna().all(axis=1).values
    res["raw_mae_all_models_present"] = {f"lead {L}": {m: float(np.abs(d[f"{v}_{m}"].values[ok & (d.lead.values == L)] - y[ok & (d.lead.values == L)]).mean())
                                                       for m in allm} for L in (1, 5)}
    res["raw_mae_rows"] = int((ok & (d.lead.values == 1)).sum())
    return res


SETS_BASE = "3 models (served)"


def main():
    t0 = time.time()
    df = frame()
    have = {m: int(df[f"tmax_{m}"].notna().sum()) for m in SHORT.values() if f"tmax_{m}" in df}
    print("extra-model rows at the stations:", have, flush=True)
    out = {"note": __doc__.split("Usage")[0].strip(), "data": str(DATA.relative_to(REPO)).replace("\\", "/"), "variables": {}}
    for v in ("tmax", "tmin", "precip"):
        out["variables"][v] = r = run_variable(df, v)
        for period in ("cv", "holdout_2026"):
            for name, x in r[period].items():
                if "mean_diff" in x:
                    print(f"{v} {period} {name}: {x['crps_3_models']:.3f} -> {x['crps']:.3f} ({x['mean_diff']:+.3f}, "
                          f"95% {x['ci95'][0]:+.3f}..{x['ci95'][1]:+.3f}, p {x['dm_p']:.2g}; {x['days']} days from {x['first_day']})", flush=True)
        print(f"{v} raw MAE, lead 1:", {m: round(e, 2) for m, e in r["raw_mae_all_models_present"]["lead 1"].items()}, flush=True)
    p = {f"{v} {per} {name}": x["dm_p"] for v, r in out["variables"].items() for per in ("cv", "holdout_2026")
         for name, x in r[per].items() if "dm_p" in x}
    from .paper_tables import holm
    out["holm_adjusted_p"] = holm(p)
    out["runtime_s"] = round(time.time() - t0)
    f = RESULTS / "runs" / "more_models.json"
    f.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("written", f, f"({out['runtime_s']} s)")


if __name__ == "__main__":
    fetch() if sys.argv[1:] == ["fetch"] else main()
