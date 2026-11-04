"""Follow-up experiments on the two weaknesses found by research.evaluate.

1. Hazard probabilities. Probabilities read off a 5-95% quantile forecast cannot go below 2.5% or above 97.5%, which
   costs Brier skill for rare events (heavy rain occurs on 0.8% of days). We compare those quantile-derived
   probabilities with direct probabilistic classifiers for each hazard: L2 logistic regression and a regularised
   LightGBM classifier, on the same predictors and the same blocked cross-validation.
2. Combining post-processors. Quantile averaging (Vincentisation) of linear MOS and the QRNN.

Usage: python -m research.experiments
Writes research/results/experiments.json and, for hazards where a direct model has the better cross-validated Brier
score, deploys it to backend/nwp_models/events.pickle (the live app then uses it for that hazard).
"""
import json
import pickle
import time

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from . import metrics as M
from .config import EVENTS, MODELS_DIR, PROCESSED, QUANTILES, RESULTS, VARS
from .evaluate import LV, SRC, LinearMOS, _finite, features, fit_frame, folds, significance, summarize
from .deep import NeuralPostprocessor
from .emos import EMOS

DIRECT = ["logistic", "lgbm_clf"]


def event_features(df, v, t):
    """Quantile-model predictors plus how many raw models reach the threshold and how far the wettest/hottest one goes."""
    X = features(df, v)
    raw = df[[f"{v}_{s}" for s in SRC]].values
    X["n_models_over"] = (raw >= t).sum(axis=1)
    X["max_minus_t"] = raw.max(axis=1) - t
    if v == "precip":  # rain is skewed; logs help the linear model
        X["log_mean"] = np.log1p(np.clip(X[f"{v}_mean"], 0, None))
        X["log_max"] = np.log1p(np.clip(raw.max(axis=1), 0, None))
    return X.astype(float)


class Logistic:
    """L2-regularised logistic regression on standardised predictors (no sklearn dependency)."""

    def __init__(self, v, t, op, l2=1.0):
        self.v, self.t, self.op, self.l2 = v, t, op, l2

    def fit(self, df, y):
        X = event_features(df, self.v, self.t).values
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-9
        Z = np.column_stack([np.ones(len(X)), (X - self.mu) / self.sd])
        n = len(y)

        def loss(w):
            z = Z @ w
            nll = np.logaddexp(0, z).sum() - y @ z
            return nll / n + self.l2 * (w[1:] @ w[1:]) / n, (Z.T @ (1 / (1 + np.exp(-z)) - y) + 2 * self.l2 * np.r_[0, w[1:]]) / n

        w0 = np.zeros(Z.shape[1])
        w0[0] = np.log((y.mean() + 1e-6) / (1 - y.mean() + 1e-6))
        self.w = minimize(loss, w0, jac=True, method="L-BFGS-B").x
        return self

    def predict(self, df):
        X = event_features(df, self.v, self.t).values
        z = np.column_stack([np.ones(len(X)), (X - self.mu) / self.sd]) @ self.w
        return 1 / (1 + np.exp(-z))


class LGBMClassifier:
    def __init__(self, v, t, op):
        self.v, self.t, self.op = v, t, op

    def fit(self, df, y):
        self.m = lgb.LGBMClassifier(objective="binary", n_estimators=300, learning_rate=0.03, num_leaves=8,
                                    min_child_samples=200, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                                    reg_lambda=5.0, verbose=-1).fit(event_features(df, self.v, self.t), y)
        return self

    def predict(self, df):
        return self.m.predict_proba(event_features(df, self.v, self.t))[:, 1]


class QuantileEvent:
    """Hazard probability read off one quantile post-processor (e.g. heat from MOS quantiles), saved so the app serves
    exactly the method that was verified rather than whichever quantile model is deployed for the variable."""

    def __init__(self, method, v, t, op):
        self.method, self.v, self.t, self.op = method, v, t, op

    def fit(self, df, y=None):
        from .evaluate import make
        self.model = make(self.method, self.v).fit(df)
        return self

    def predict(self, df):
        return M.prob_exceed(self.model.predict(df), LV, self.t, self.op)


def make_event_model(name, v, t, op):
    if name.endswith("_quantiles"):
        return QuantileEvent(name[: -len("_quantiles")], v, t, op)
    return Logistic(v, t, op) if name == "logistic" else LGBMClassifier(v, t, op)


SERVED = lambda m: m != "raw_ens"  # raw_ens is computed live from the three models; every other choice is a saved model


def outcome(df, v, op, t, col="obs_{v}"):
    y = df[col.format(v=v)].values
    return ((y >= t) if op == ">=" else (y < t)).astype(float), ~np.isnan(y)


def brier_significance(df, p_a, p_b, o, ok):
    """Daily mean Brier difference a-b (negative = a better), block-bootstrap CI, Diebold-Mariano p."""
    d = pd.Series((p_a[ok] - o[ok]) ** 2 - (p_b[ok] - o[ok]) ** 2).groupby(df.date.values[ok]).mean()
    lo, hi = M.block_bootstrap_ci(d.values)
    _, pval = M.diebold_mariano(d.values)
    return {"mean_diff": float(d.mean()), "ci95": [float(lo), float(hi)], "dm_p": float(pval), "n_days": int(len(d))}


def score_events(df, probs, p_clim, events, col="obs_{v}"):
    out = {}
    for ev, (v, op, t) in events.items():
        o, ok = outcome(df, v, op, t, col)
        bs_clim = M.brier(p_clim[ev][ok], o[ok])
        dates = df.date.values[ok]
        res = {"base_rate": float(o[ok].mean()), "n_events": int(o[ok].sum()),
               "n_event_days": int(pd.Series(o[ok]).groupby(dates).max().sum()), "methods": {}}
        for name, p in probs[ev].items():
            pk, ob = p[ok], o[ok].astype(bool)
            bins = np.clip((pk * 10).astype(int), 0, 9)
            res["methods"][name] = {
                "bss_vs_clim": float(1 - M.brier(pk, ob) / bs_clim), "auc": float(M.roc_auc(pk, ob)),
                "bss_ci95": M.bss_ci(pk, p_clim[ev][ok], o[ok], dates),
                "reliability": [{"p_mean": float(pk[bins == k].mean()), "o_freq": float(ob[bins == k].mean()),
                                 "n": int((bins == k).sum())} for k in range(10) if (bins == k).any()],
                "rev": dict(zip(map(str, [0.05, 0.1, 0.2, 0.3, 0.5]),
                                map(float, M.relative_economic_value(pk, ob, ob.mean(), [0.05, 0.1, 0.2, 0.3, 0.5])))),
            }
        out[ev] = res
    return out


def self_check():
    rng = np.random.default_rng(0)
    n = 4000
    df = pd.DataFrame({f"precip_{s}": rng.gamma(0.6, 8, n) for s in SRC})
    for c in ["lead", "sin_doy", "cos_doy", "latitude", "longitude", "elevation_m", "clim_mean_precip"]:
        df[c] = rng.normal(size=n)
    y = (df[[f"precip_{s}" for s in SRC]].mean(axis=1) + rng.normal(0, 3, n) >= 15).astype(float).values
    p = Logistic("precip", 15, ">=").fit(df, y).predict(df)
    assert 0 < p.min() and p.max() < 1 and M.roc_auc(p, y.astype(bool)) > 0.9, "logistic self-check failed"
    assert abs(p.mean() - y.mean()) < 0.02, "logistic is not calibrated in the mean"


def main():
    self_check()
    t0 = time.time()
    df = pd.read_csv(PROCESSED / "pairs.csv.gz", parse_dates=["date"]).reset_index(drop=True)
    clim = pd.read_csv(PROCESSED / "climatology.csv.gz")
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    cq = df[["location", "doy"]].merge(clim, on=["location", "doy"], how="left")
    clim_q = {v: cq[[f"clim_q{q:.2f}_{v}" for q in LV]].values for v in VARS}
    p_clim = {ev: M.prob_exceed(clim_q[v], LV, t, op) for ev, (v, op, t) in EVENTS.items()}

    # out-of-fold forecasts: MOS and QRNN quantiles, MOS+QRNN average, and the direct hazard models
    oof = {v: {m: np.full((len(df), len(LV)), np.nan) for m in ("mos", "emos", "qrnn")} for v in VARS}
    p_direct = {ev: {m: np.full(len(df), np.nan) for m in DIRECT} for ev in EVENTS}
    for name, tr, te in folds(df.date):
        train, test = df[tr], df[te]
        for v in VARS:
            oof[v]["mos"][te] = LinearMOS(v).fit(train).predict(test)
            oof[v]["emos"][te] = EMOS(v).fit(train).predict(test)
            oof[v]["qrnn"][te] = NeuralPostprocessor("qrnn", v).fit(train).predict(test)
        for ev, (v, op, t) in EVENTS.items():
            y, ok = outcome(train, v, op, t)
            for m in DIRECT:
                p_direct[ev][m][te] = make_event_model(m, v, t, op).fit(train[ok], y[ok]).predict(test)
        print(f"fold {name} done ({time.time() - t0:.0f}s)", flush=True)

    for v in VARS:
        oof[v]["mos_qrnn_avg"] = (oof[v]["mos"] + oof[v]["qrnn"]) / 2
        oof[v]["raw_ens"] = np.quantile(df[[f"{v}_{s}" for s in SRC]].values, LV, axis=1).T
        oof[v]["climatology"] = clim_q[v]

    # 1. hazard probabilities: quantile-derived vs direct
    probs = {ev: {"raw_ens": M.prob_exceed(oof[v]["raw_ens"], LV, t, op),
                  "qrnn_quantiles": M.prob_exceed(oof[v]["qrnn"], LV, t, op),
                  "mos_quantiles": M.prob_exceed(oof[v]["mos"], LV, t, op),
                  "emos_quantiles": M.prob_exceed(oof[v]["emos"], LV, t, op), **p_direct[ev]}
             for ev, (v, op, t) in EVENTS.items()}
    events = score_events(df, probs, p_clim, EVENTS)
    choice, sig = {}, {}
    ALL_METHODS = ("raw_ens", "qrnn_quantiles", "mos_quantiles", "emos_quantiles", *DIRECT)
    for ev, (v, op, t) in EVENTS.items():
        o, ok = outcome(df, v, op, t)
        cands = {m: events[ev]["methods"][m]["bss_vs_clim"] for m in ALL_METHODS}
        choice[ev] = max(cands, key=cands.get)
        sig[ev] = {f"{m}_vs_qrnn_quantiles": brier_significance(df, probs[ev][m], probs[ev]["qrnn_quantiles"], o, ok) for m in DIRECT} | \
                  {f"{m}_vs_raw_ens": brier_significance(df, probs[ev][m], probs[ev]["raw_ens"], o, ok) for m in DIRECT}

    # the same out-of-fold rain-hazard probabilities scored against IMD gauge-gridded rain
    has_imd = df.imd_precip.notna().values
    rain_ev = {k: e for k, e in EVENTS.items() if e[0] == "precip"}
    imd = score_events(df[has_imd].reset_index(drop=True), {ev: {m: p[has_imd] for m, p in probs[ev].items()} for ev in rain_ev},
                       {ev: p_clim[ev][has_imd] for ev in rain_ev}, rain_ev, col="imd_{v}")

    # the same hazard probabilities scored against real station observations (IMD synoptic, via NOAA ISD)
    stn = {}
    if "stn_precip" in df:
        has_stn = df[[f"stn_{v}" for v in VARS]].notna().any(axis=1).values
        if has_stn.any():
            stn = score_events(df[has_stn].reset_index(drop=True),
                               {ev: {m: p[has_stn] for m, p in probs[ev].items()} for ev in EVENTS},
                               {ev: p_clim[ev][has_stn] for ev in EVENTS}, EVENTS, col="stn_{v}")

    # 2. combining post-processors
    combo = summarize(df, {v: {m: oof[v][m] for m in ("climatology", "raw_ens", "mos", "qrnn", "mos_qrnn_avg")} for v in VARS}, "obs_{v}")
    combo_sig = {v: significance(df, oof, "mos_qrnn_avg", "qrnn", variables=[v])[v] for v in VARS}

    # deploy the best cross-validated method for each hazard; everything except raw_ens is saved as a model, so the app
    # serves the same method that was verified (rain hazards learn from IMD gauge rain, like the rain quantile model)
    deploy = {ev: m for ev, m in choice.items()}
    models = {}
    for ev, m in deploy.items():
        if SERVED(m):
            v, op, t = EVENTS[ev]
            dfit = fit_frame(df, v)  # rain hazards learn from IMD gauge rain, like the rain quantile model
            y, ok = outcome(dfit, v, op, t)
            models[ev] = make_event_model(m, v, t, op).fit(dfit[ok], y[ok])
    meta = json.load(open(MODELS_DIR / "meta.json", encoding="utf-8"))
    if not meta.get("served"):  # the served forecast (research.served) derives every hazard from one distribution
        with open(MODELS_DIR / "events.pickle", "wb") as f:
            pickle.dump(models, f)
        meta["event_models"] = deploy  # includes raw_ens/qrnn_quantiles/mos_quantiles for reference
        json.dump(meta, open(MODELS_DIR / "meta.json", "w", encoding="utf-8"), indent=2)

    out = {"note": "Same data and blocked cross-validation as metrics.json. Brier skill against ERA5 daily climatology.",
           "hazards": events, "hazard_choice": choice, "hazard_significance": sig, "hazards_vs_imd": imd,
           "hazards_vs_station": stn,
           "combination": combo, "combination_significance_vs_qrnn": combo_sig, "deployed_event_models": deploy,
           "runtime_s": round(time.time() - t0)}
    json.dump(_finite(out), open(RESULTS / "experiments.json", "w", encoding="utf-8"), indent=1, allow_nan=False)
    print(f"done in {time.time() - t0:.0f}s; hazard models deployed: {deploy}")


if __name__ == "__main__":
    main()
