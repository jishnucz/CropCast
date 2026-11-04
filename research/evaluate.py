"""Cross-validated comparison of raw NWP, climatology, linear MOS, LightGBM quantile regression and two neural
post-processors (quantile MLP, model-token Transformer).

Usage: python -m research.evaluate
Writes research/results/metrics.json and, for each variable, the best cross-validated method to backend/nwp_models/.
"""
import json
import pickle
import time

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import metrics as M
from .config import DATA_DIR, EVENTS, HOLDOUT, LEADS, MODELS_DIR, OOF_DIR, PAIRS, QUANTILES, RAIN_TARGET, RAIN_WINDOW, REPO, RESULTS, STATIONS, VARS
from .deep import NeuralPostprocessor
from .emos import EMOS

LV = np.array(QUANTILES)
SRC = ["gfs", "ecmwf", "icon"]
STATIC = ["lead", "sin_doy", "cos_doy", "latitude", "longitude", "elevation_m"]
LGB_PARAMS = {}  # set in main() from research/results/tuning.json (chosen on 2025-only data by research/tune.py)
TRAINED = ["mos", "emos", "lgbm", "qrnn", "transformer"]
ROLLING = ["mos", "emos", "qrnn"]  # methods in the rolling-origin test (the neural ones dominate its run time)
COST_LOSS = [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
EVENT_FOR_STAGE = {"Germination": "rain_35", "Vegetative": "heat_36", "Panicle": "dry_day", "Flowering": "heat_35",
                   "GrainFilling": "dry_day", "Maturity": "rain_35"}


def features(df, v):
    X = df[[f"{v}_{s}" for s in SRC] + STATIC + [f"clim_mean_{v}"]].copy()
    X[f"{v}_mean"] = df[[f"{v}_{s}" for s in SRC]].mean(axis=1)
    X[f"{v}_spread"] = df[[f"{v}_{s}" for s in SRC]].std(axis=1)
    return X


class LGBMQuantile:
    def __init__(self, v):
        self.v, self.static = v, list(STATIC)

    def _X(self, df):
        X = features(df, self.v)
        return X[[c for c in X.columns if c not in {"latitude", "longitude"} - set(self.static)]]

    def fit(self, df):
        X = self._X(df)
        self.models = [lgb.LGBMRegressor(objective="quantile", alpha=q, **LGB_PARAMS).fit(X, df[f"obs_{self.v}"])
                       for q in LV]
        return self

    def predict(self, df):
        q = np.sort(np.column_stack([m.predict(self._X(df)) for m in self.models]), axis=1)
        return np.clip(q, 0, None) if self.v == "precip" else q


class LinearMOS:
    """Per-lead OLS on the three raw forecasts and climatology, plus empirical residual quantiles."""

    def __init__(self, v):
        self.v = v

    def _A(self, g):
        return np.column_stack([np.ones(len(g)), g[[f"{self.v}_{s}" for s in SRC]].values, g[f"clim_mean_{self.v}"].values])

    def fit(self, df):
        self.coef = {}
        for lead, g in df.groupby("lead"):
            A = self._A(g)
            c, *_ = np.linalg.lstsq(A, g[f"obs_{self.v}"].values, rcond=None)
            self.coef[int(lead)] = (c, np.quantile(g[f"obs_{self.v}"].values - A @ c, LV))
        return self

    def predict(self, df):
        q = np.empty((len(df), len(LV)))
        for lead, (c, rq) in self.coef.items():
            m = (df.lead == lead).values
            q[m] = (self._A(df[m]) @ c)[:, None] + rq[None, :]
        return np.clip(q, 0, None) if self.v == "precip" else q


def window0830(df):
    """Rows with NWP rain on the 08:30-08:30 IST window, with those values in the precip_<model> columns."""
    cols = [f"precip0830_{s}" for s in SRC]
    if not set(cols) <= set(df.columns):
        return df.iloc[:0]
    d = df[df[cols].notna().all(axis=1)].copy()
    d[[f"precip_{s}" for s in SRC]] = d[cols].values
    return d


def fit_frame(df, v):
    """Rows and target a deployed model for v is trained on: for rain, IMD gauge-gridded rain (config.RAIN_TARGET),
    with NWP rain on the same 08:30-08:30 window when config.RAIN_WINDOW is "0830"."""
    if v == "precip" and RAIN_TARGET:
        d = window0830(df) if RAIN_WINDOW == "0830" else df
        return d[d[RAIN_TARGET].notna()].assign(obs_precip=lambda x: x[RAIN_TARGET])
    return df


def rain_target_note(df):
    if not RAIN_TARGET:
        return "ERA5"
    window = ", 08:30-08:30 IST window" if RAIN_WINDOW == "0830" else ""
    return f"IMD 0.25 deg gauge-gridded rain{window}, through {df.loc[df[RAIN_TARGET].notna(), 'date'].max().date()}"


def make(method, v):
    if method == "mos":
        return LinearMOS(v)
    if method == "emos":
        return EMOS(v)
    if method == "lgbm":
        return LGBMQuantile(v)
    return NeuralPostprocessor(method, v)


def point(x):
    return np.repeat(np.asarray(x)[:, None], len(LV), axis=1)


def predictions(train, test, v, clim_q):
    """All methods' quantile forecasts for one variable on one test block."""
    p = {f"raw_{s}": point(test[f"{v}_{s}"]) for s in SRC}
    p["raw_mean"] = point(test[[f"{v}_{s}" for s in SRC]].mean(axis=1))
    p["raw_ens"] = np.quantile(test[[f"{v}_{s}" for s in SRC]].values, LV, axis=1).T
    p["climatology"] = clim_q
    for m in TRAINED:
        p[m] = make(m, v).fit(train).predict(test)
    return p


def folds(dates):
    """Blocked CV: consecutive two-month periods are test blocks; training excludes a 7-day buffer around each."""
    block = (dates.dt.year - dates.dt.year.min()) * 6 + (dates.dt.month - 1) // 2
    for b in sorted(block.unique()):
        test = (block == b).values
        lo, hi = dates[test].min() - pd.Timedelta(days=7), dates[test].max() + pd.Timedelta(days=7)
        yield f"{dates[test].min().date()}..{dates[test].max().date()}", ((dates < lo) | (dates > hi)).values, test


def rice_stage(dates):
    cal = pd.read_csv(REPO / "data" / "palakkad_rice_stage_calendar.csv")
    sow = {"Virippu": 121, "Mundakan": 258, "Puncha": 349}  # day-of-year, as used by the advisory engine (SOW_DOY)
    stage = pd.Series("None", index=dates.index)
    for season, sow_doy in sow.items():
        days = (dates.dt.dayofyear - sow_doy) % 365 + 1
        for r in cal[cal.season == season].itertuples():
            stage[(days >= r.start_day) & (days <= r.end_day)] = r.stage_name
    return stage


def summarize(df, preds, obs_col, variables=VARS):
    out = {}
    for v in variables:
        y = df[obs_col.format(v=v)].values
        ok = ~np.isnan(y)
        out[v] = {}
        for name, q in preds[v].items():
            med = q[:, len(LV) // 2]
            crps = M.qs_crps(y[ok], q[ok], LV)
            r = {"crps": float(crps.mean()), "mae": float(np.abs(y[ok] - med[ok]).mean()),
                 "rmse": float(np.sqrt(((y[ok] - med[ok]) ** 2).mean())), "bias": float((med[ok] - y[ok]).mean()),
                 "coverage90": float(((y[ok] >= q[ok, 0]) & (y[ok] <= q[ok, -1])).mean()), "n": int(ok.sum()),
                 "width90": float((q[ok, -1] - q[ok, 0]).mean()),
                 "rank_hist": np.bincount((q[ok] < y[ok, None]).sum(axis=1), minlength=len(LV) + 1).astype(float)
                 .__truediv__(max(1, ok.sum())).round(4).tolist(),
                 "by_lead": {}}
            for lead in LEADS:
                m = ok & (df.lead == lead).values
                r["by_lead"][lead] = {"crps": float(M.qs_crps(y[m], q[m], LV).mean()),
                                      "mae": float(np.abs(y[m] - med[m]).mean())}
            out[v][name] = r
        ref = out[v]["climatology"]["crps"]
        for name in out[v]:
            out[v][name]["crpss_vs_clim"] = 1 - out[v][name]["crps"] / ref
    return out


def significance(df, preds, a, b, obs_col="obs_{v}", variables=VARS):
    """Daily mean CRPS difference a-b (negative = a better), block-bootstrap CI and Diebold-Mariano test."""
    out = {}
    for v in variables:
        y = df[obs_col.format(v=v)].values
        ok = ~np.isnan(y)
        d = pd.Series(M.qs_crps(y[ok], preds[v][a][ok], LV) - M.qs_crps(y[ok], preds[v][b][ok], LV)) \
            .groupby(df.date.values[ok]).mean()
        lo, hi = M.block_bootstrap_ci(d.values)
        stat, pval = M.diebold_mariano(d.values)
        out[v] = {"mean_diff": float(d.mean()), "ci95": [float(lo), float(hi)], "dm_stat": float(stat),
                  "dm_p": float(pval), "n_days": int(len(d))}
    return out


def event_scores(df, preds, clim_q, obs_col="obs_{v}", events=EVENTS):
    out = {}
    for ev, (v, op, t) in events.items():
        y = df[obs_col.format(v=v)].values
        ok = ~np.isnan(y)
        y, o = y[ok], ((y >= t) if op == ">=" else (y < t))[ok]
        base = float(o.mean())
        p_clim = M.prob_exceed(clim_q[v][ok], LV, t, op)
        bs_clim = M.brier(p_clim, o)
        leads = df.lead.values[ok]
        res = {"variable": v, "threshold": t, "op": op, "base_rate": base, "n_events": int(o.sum()),
               "n_event_days": int(pd.Series(o).groupby(df.date.values[ok]).max().sum()), "methods": {}}
        for name, q in preds[v].items():
            p = M.prob_exceed(q[ok], LV, t, op)
            bins = np.clip((p * 10).astype(int), 0, 9)
            rel = [{"p_mean": float(p[bins == k].mean()), "o_freq": float(o[bins == k].mean()), "n": int((bins == k).sum())}
                   for k in range(10) if (bins == k).any()]
            res["methods"][name] = {
                "brier": float(M.brier(p, o)), "bss_vs_clim": float(1 - M.brier(p, o) / bs_clim),
                "auc": float(M.roc_auc(p, o)), "pod": float((p >= 0.5)[o].mean()) if o.any() else None,
                "bss_ci95": M.bss_ci(p, p_clim, o, df.date.values[ok]),
                "far": float((~o)[p >= 0.5].mean()) if (p >= 0.5).any() else None,
                "rev": dict(zip(map(str, COST_LOSS), map(float, M.relative_economic_value(p, o, base, COST_LOSS)))),
                "reliability": rel,
                "bss_by_lead": {int(lead): float(1 - M.brier(p[m], o[m]) / M.brier(p_clim[m], o[m]))
                                for lead in LEADS if (m := leads == lead).any() and M.brier(p_clim[m], o[m]) > 0},
            }
        out[ev] = res
    return out


def stage_scores(df, preds, clim_q, stage):
    """The hazard that matters in each rice stage, scored only on days in that stage."""
    st, skipped = {}, {}
    for s, ev in EVENT_FOR_STAGE.items():
        v, op, t = EVENTS[ev]
        m = (stage == s).values
        y = df.loc[m, f"obs_{v}"].values
        o = (y >= t) if op == ">=" else (y < t)
        if m.sum() == 0 or o.sum() < 30:  # too few events for a stable Brier score
            skipped[s] = {"event": ev, "n_days": int(m.sum()), "n_events": int(o.sum())}
            continue
        p_clim = M.prob_exceed(clim_q[v][m], LV, t, op)
        st[s] = {"event": ev, "n_days": int(m.sum()), "n_events": int(o.sum()), "methods": {}}
        for name in ["raw_mean", "raw_ens", *TRAINED]:
            p = M.prob_exceed(preds[v][name][m], LV, t, op)
            st[s]["methods"][name] = {"bss_vs_clim": float(1 - M.brier(p, o) / M.brier(p_clim, o)),
                                      "auc": float(M.roc_auc(p, o))}
    return st, skipped



def _finite(x):
    """NaN/inf -> None so metrics.json is strict JSON that any client can parse."""
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite(v) for v in x]
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x

def configure():
    """Apply the tuned LightGBM settings and feature set (shared by main() and research.update's refit)."""
    global STATIC
    tuning = RESULTS / "tuning.json"
    if not tuning.exists():
        raise SystemExit("Run `python -m research.tune` first")
    tuned = json.load(open(tuning, encoding="utf-8"))
    chosen = tuned["candidates"][tuned["chosen"]]
    LGB_PARAMS.update(chosen["params"], subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
    if chosen["drop_latlon"]:
        STATIC = [c for c in STATIC if c not in ("latitude", "longitude")]
    return tuned, chosen


def main():
    tuned, chosen = configure()
    t0 = time.time()
    df = pd.read_csv(PAIRS, parse_dates=["date"]).reset_index(drop=True)
    clim = pd.read_csv(DATA_DIR / "climatology.csv.gz")
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    cq = df[["location", "doy"]].merge(clim, on=["location", "doy"], how="left")
    clim_q = {v: cq[[f"clim_q{q:.2f}_{v}" for q in LV]].values for v in VARS}

    # 1. blocked cross-validation (out-of-fold predictions for every row)
    oof = {v: {} for v in VARS}
    for name, tr, te in folds(df.date):
        for v in VARS:
            for meth, q in predictions(df[tr], df[te], v, clim_q[v][te]).items():
                oof[v].setdefault(meth, np.full((len(df), len(LV)), np.nan))[te] = q
        print(f"fold {name} done ({time.time() - t0:.0f}s)", flush=True)

    scores = summarize(df, oof, "obs_{v}")
    best = {v: min(TRAINED, key=lambda m: scores[v][m]["crps"]) for v in VARS}
    stage = rice_stage(df.date)
    st, st_skipped = stage_scores(df, oof, clim_q, stage)
    results = {
        "data": {"rows": int(len(df)), "locations": int(df.location.nunique()), "start": str(df.date.min().date()),
                 "end": str(df.date.max().date()), "leads": list(LEADS), "quantiles": QUANTILES,
                 "cv": "blocked by two-month periods, 7-day buffer", "truth": "ERA5 (Open-Meteo archive)",
                 "lgbm_config": tuned["chosen"], "lgbm_params": chosen["params"], "features_static": STATIC,
                 "tuning_note": "LightGBM settings were chosen on 2025 data (research.tune), which also lies inside the "
                                "cross-validation, so the lgbm row is slightly optimistic. No other method was tuned on "
                                "test data. The 2026 hold-out (chronological_2026*) is clean for every method."},
        "scores": scores,
        "best_method": best,
        "significance": {f"{m}_vs_{ref}": significance(df, oof, m, ref)
                         for m in TRAINED for ref in ("raw_ens", "climatology")} |
                        {f"best_vs_{m}": {v: significance(df, oof, best[v], m, variables=[v])[v]
                                          for v in VARS if best[v] != m} for m in TRAINED},
        "events": event_scores(df, oof, clim_q),
        "stage_events": st,
        "stage_events_skipped": st_skipped,
    }

    # 2. independent references: the same out-of-fold forecasts scored against NASA POWER and IMD gauge-gridded rain
    has_pw = df[[f"power_{v}" for v in VARS]].notna().all(axis=1).values
    results["scores_vs_nasa_power"] = summarize(df[has_pw], {v: {k: q[has_pw] for k, q in oof[v].items()} for v in VARS},
                                                "power_{v}")
    has_imd = df.imd_precip.notna().values
    if has_imd.any():
        sub = df[has_imd].reset_index(drop=True)
        sub_p = {"precip": {k: q[has_imd] for k, q in oof["precip"].items()}}
        sub_c = {"precip": clim_q["precip"][has_imd]}
        rain_events = {k: e for k, e in EVENTS.items() if e[0] == "precip"}
        results["vs_imd"] = {
            "note": "IMD 0.25 deg gauge-based gridded rainfall; IMD day D (24 h to 08:30 IST) assigned to day D-1",
            "period": [str(sub.date.min().date()), str(sub.date.max().date())],
            "scores": summarize(sub, sub_p, "imd_{v}", variables=["precip"]),
            "events": event_scores(sub, sub_p, sub_c, obs_col="imd_{v}", events=rain_events),
            "significance": {f"{m}_vs_raw_ens": significance(sub, sub_p, m, "raw_ens", "imd_{v}", ["precip"])
                             for m in TRAINED},
        }

    # 2b. real surface observations: IMD synoptic station(s) via NOAA ISD (independent of ERA5 and of the training data)
    stn_cols = [f"stn_{v}" for v in VARS]
    has_stn = df[stn_cols].notna().any(axis=1).values if set(stn_cols) <= set(df.columns) else np.zeros(len(df), bool)
    if has_stn.any():
        sub = df[has_stn].reset_index(drop=True)
        sub_p = {v: {k: q[has_stn] for k, q in oof[v].items()} for v in VARS}
        sub_c = {v: clim_q[v][has_stn] for v in VARS}
        results["vs_station"] = {
            "note": "IMD synoptic station reports (FM-12, NOAA ISD): Tmax at 17:30 IST, Tmin at 08:30 IST, 24 h rain "
                    "to 08:30 IST assigned to the previous day; omitted rain group = 0 mm. Point observations, so "
                    "scores include ERA5-grid vs point representativeness error.",
            "locations": sorted(sub.location.unique().tolist()),
            "period": [str(sub.date.min().date()), str(sub.date.max().date())],
            "n_days": {v: int(sub[f"stn_{v}"].notna().groupby(sub.date).any().sum()) for v in VARS},
            "era5_vs_station": {v: {"bias": float((sub[f"obs_{v}"] - sub[f"stn_{v}"]).mean()),
                                    "mae": float((sub[f"obs_{v}"] - sub[f"stn_{v}"]).abs().mean()),
                                    "r": float(sub[[f"obs_{v}", f"stn_{v}"]].corr().iloc[0, 1])} for v in VARS},
            "scores": summarize(sub, sub_p, "stn_{v}"),
            "events": event_scores(sub, sub_p, sub_c, obs_col="stn_{v}"),
            "significance": {f"{m}_vs_raw_ens": significance(sub, sub_p, m, "raw_ens", "stn_{v}") for m in TRAINED}
                            | {f"{m}_vs_emos": significance(sub, sub_p, m, "emos", "stn_{v}") for m in TRAINED if m != "emos"},
            "by_station": {},
        }
        for loc in sorted(sub.location.unique()):
            k = (sub.location == loc).values
            s_loc = summarize(sub[k].reset_index(drop=True), {v: {m: q[k] for m, q in sub_p[v].items()} for v in VARS}, "stn_{v}")
            results["vs_station"]["by_station"][loc] = {
                "period": [str(sub.date[k].min().date()), str(sub.date[k].max().date())],
                "n_days": {v: int(sub[k][f"stn_{v}"].notna().groupby(sub.date[k]).any().sum()) for v in VARS},
                "scores": {v: {m: {x: r[x] for x in ("crps", "mae", "bias", "coverage90", "crpss_vs_clim", "n")}
                               for m, r in s_loc[v].items()} for v in VARS}}

        # out-of-fold forecasts at the station sites, for research.paper_tables (official-forecast comparison and
        # point-scale recalibration); kept in the gitignored raw folder
        at = df.location.isin(list(STATIONS)).values
        np.savez_compressed(OOF_DIR / "oof_stations.npz", date=df.date[at].dt.strftime("%Y-%m-%d").to_numpy("U10"),
                            location=df.location[at].to_numpy("U40"), lead=df.lead.values[at],
                            **{f"{v}__{m}": q[at].astype(np.float32) for v in VARS for m, q in oof[v].items()})

    # 2c. rolling origin: what the deployed system does (retrain on the past only); quarters from 2025
    roll = {v: {m: np.full((len(df), len(LV)), np.nan) for m in ROLLING} for v in VARS}
    q_start = pd.date_range("2025-01-01", df.date.max(), freq="QS")
    for a in q_start:
        tr_r = (df.date < a - pd.Timedelta(days=7)).values
        te_r = ((df.date >= a) & (df.date < a + pd.DateOffset(months=3))).values
        if te_r.sum() == 0:
            continue
        for v in VARS:
            for m in ROLLING:
                roll[v][m][te_r] = make(m, v).fit(df[tr_r]).predict(df[te_r])
        print(f"rolling origin {a.date()} done ({time.time() - t0:.0f}s)", flush=True)
    rmask = ~np.isnan(roll["tmax"][ROLLING[0]][:, 0])
    rsub = df[rmask].reset_index(drop=True)
    rp = {v: {**{m: q[rmask] for m, q in roll[v].items()},
              "raw_ens": oof[v]["raw_ens"][rmask], "climatology": clim_q[v][rmask]} for v in VARS}
    results["rolling_origin"] = {"note": "Quarterly retraining on all earlier data (7-day gap), as in operation.",
                                 "period": [str(rsub.date.min().date()), str(rsub.date.max().date())],
                                 "vs_era5": summarize(rsub, rp, "obs_{v}")}
    k = rsub[[f"stn_{v}" for v in VARS]].notna().any(axis=1).values if "stn_tmax" in rsub else np.zeros(len(rsub), bool)
    if k.sum() >= 30:
        results["rolling_origin"]["vs_station"] = summarize(rsub[k].reset_index(drop=True),
                                                            {v: {m: q[k] for m, q in rp[v].items()} for v in VARS}, "stn_{v}")

    # 3. chronological hold-out: train on 2024-2025, test on 2026
    tr, te = (df.date < HOLDOUT[0]).values, ((df.date >= HOLDOUT[0]) & (df.date <= HOLDOUT[1])).values
    chrono = {v: predictions(df[tr], df[te], v, clim_q[v][te]) for v in VARS}
    results["chronological_2026"] = summarize(df[te].reset_index(drop=True), chrono, "obs_{v}")
    # the same 2026 forecasts against real station observations (Ogimet SYNOP; never seen in training or tuning)
    dte = df[te].reset_index(drop=True)
    k = dte[[f"stn_{v}" for v in VARS]].notna().any(axis=1).values if "stn_tmax" in dte else np.zeros(len(dte), bool)
    if k.any():
        s26 = dte[k].reset_index(drop=True)
        p26 = {v: {m: q[k] for m, q in chrono[v].items()} for v in VARS}
        results["chronological_2026_vs_station"] = {
            "period": [str(s26.date.min().date()), str(s26.date.max().date())],
            "locations": sorted(s26.location.unique().tolist()),
            "n_days": {v: int(s26[f"stn_{v}"].notna().groupby(s26.date).any().sum()) for v in VARS},
            "scores": summarize(s26, p26, "stn_{v}"),
            "events": event_scores(s26, p26, {v: clim_q[v][te][k] for v in VARS}, obs_col="stn_{v}"),
            "significance": {f"{m}_vs_{ref}": significance(s26, p26, m, ref, "stn_{v}")
                             for m in TRAINED for ref in ("raw_ens", "climatology")}}

    # 4. deploy the best cross-validated method per variable, trained on all data
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for old in MODELS_DIR.glob("*_q*.txt"):  # boosters from the earlier LightGBM-only layout
        old.unlink()
    for v in VARS:
        with open(MODELS_DIR / f"{v}.pickle", "wb") as f:
            pickle.dump(make(best[v], v).fit(fit_frame(df, v)), f)
    lg = {v: LGBMQuantile(v).fit(df) for v in VARS}
    results["feature_importance_lgbm_median_gain"] = {
        v: dict(sorted(zip(m._X(df.head(1)).columns,
                           (lambda g: (g / g.sum()).round(4).tolist())(m.models[len(LV) // 2].booster_.feature_importance("gain"))),
                       key=lambda kv: -kv[1])) for v, m in lg.items()}
    clim[["location", "doy", *[f"clim_mean_{v}" for v in VARS]]].to_csv(MODELS_DIR / "climatology_mean.csv",
                                                                          index=False, float_format="%.3f")
    df.groupby("location")[["latitude", "longitude", "elevation_m"]].first().to_csv(MODELS_DIR / "locations.csv")
    # meta.json last: the backend reloads when it changes, so every other file must already be in place.
    # While the served forecast (research.served) is in production these pickles are the research comparison only:
    # meta.json is left alone, so a re-evaluation never switches farmers to another model (audit Q, risk 1).
    meta_f = MODELS_DIR / "meta.json"
    if not (meta_f.exists() and json.loads(meta_f.read_text(encoding="utf-8")).get("served")):
        json.dump({"deployed": best, "quantiles": QUANTILES, "sources": SRC, "trained_through": str(df.date.max().date()),
                   "rain_target": rain_target_note(df), "rain_window": RAIN_WINDOW if RAIN_TARGET else None},
                  open(meta_f, "w"), indent=2)

    RESULTS.mkdir(parents=True, exist_ok=True)
    results["runtime_s"] = round(time.time() - t0)
    json.dump(_finite(results), open(RESULTS / "metrics.json", "w", encoding="utf-8"), indent=1, allow_nan=False)
    print(f"done in {time.time() - t0:.0f}s; deployed {best}")


if __name__ == "__main__":
    main()
