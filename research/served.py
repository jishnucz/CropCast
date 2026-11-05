"""The forecast the app serves, and its out-of-sample verification at the IMD stations.

One predictive distribution per variable (EMOS: Gaussian for temperature, censored logistic on sqrt(rain) for rain),
fitted for every subset of the three NWP models so a forecast survives a missing model, then recalibrated to the
point (station) scale with a PIT map per variable and season (Kuleshov et al. 2018, ICML: isotonic recalibration of
the predictive CDF). Every number the app shows -- likely range, rain/heat/dry-day chances, expected rain -- is read
from this one calibrated distribution, so the numbers cannot contradict each other and there is no 5% floor.

Why EMOS: at the stations and in the clean 2026 hold-out it is as good as or better than the neural models for all
three variables (results/metrics.json, rain_truth.json), it is analytic (exact probabilities at any threshold) and
cheap enough to refit for every model subset.

Usage: python -m research.served            evaluate (results/served.json, figures) and deploy
       python -m research.served --deploy   deploy only (daily refit)
"""
import argparse
import datetime as dt
import itertools
import json
import os
import pickle
import time

import numpy as np
import pandas as pd

from . import metrics as M
from .config import EVENTS, FIGURES, HOLDOUT, MODELS_DIR, OOF_DIR, PAIRS, RESULTS, STATIONS, VARS
from .emos import EMOS, SRC, WET, cdf, ppf
from .evaluate import fit_frame, folds, window0830

SUBSETS = [tuple(c) for r in (3, 2, 1) for c in itertools.combinations(SRC, r)]
SEASONS = ("dry", "sw", "ne")  # Jan-May, Jun-Sep (south-west monsoon), Oct-Dec (north-east monsoon)
GRID = np.linspace(0, 1, 401)
L99 = np.linspace(0.01, 0.99, 99)  # quantile levels for CRPS (quantile-score approximation, same for every method)
EV = {**EVENTS, "rain_2.5": ("precip", ">=", 2.5), "rain_5": ("precip", ">=", 5.0)}
# variables the three station locations take from EMOS on the station's own record, in a candidate built with
# --deploy --station-emos. Chosen in research/results/runs/extensions.json: better than the deployed form in
# cross-validation (Holm p < 0.05) and not worse on the 2026 hold-out; rain did not improve. Routine refits keep
# production's configuration, so the gate's consistency check (meant for same-configuration refits) stays meaningful.
STATION_EMOS = ("tmax", "tmin")


def season_of(dates):
    m = pd.DatetimeIndex(dates).month
    return np.where(m <= 5, 0, np.where(m <= 9, 1, 2))


class PitMap:
    """Monotone map g with calibrated P(Y <= t) = g(F(t)); g is the empirical CDF of out-of-sample PIT values at the
    stations, per season. Identity where a season has too few cases."""

    def fit(self, u, season, min_n=300):
        self.g = []
        for s in range(len(SEASONS)):
            x = np.sort(u[season == s])
            g = np.searchsorted(x, GRID, side="right") / len(x) if len(x) >= min_n else GRID.copy()
            g = 0.5 * g + 0.5 * np.r_[g[1:], 1.0]  # mid-step, so the inverse is well defined
            g[0], g[-1] = 0.0, 1.0
            self.g.append(np.maximum.accumulate(g) + 1e-9 * GRID)  # strictly increasing for np.interp inversion
        return self

    def apply(self, p, season):
        p, season = np.broadcast_arrays(np.asarray(p, float), np.asarray(season))
        out = np.empty(p.shape)
        for s in range(len(SEASONS)):
            k = season == s
            out[k] = np.interp(p[k], GRID, self.g[s])
        return np.clip(out, 0, 1)

    def inverse(self, tau, season):
        tau, season = np.broadcast_arrays(np.asarray(tau, float), np.asarray(season))
        out = np.empty(tau.shape)
        for s in range(len(SEASONS)):
            k = season == s
            out[k] = np.interp(tau[k], self.g[s], GRID)
        return np.clip(out, 1e-6, 1 - 1e-6)


def pit(v, mu, sd, y, rng):
    """PIT of each observation; for rain a dry observation is spread uniformly over the probability of 0 mm."""
    u = cdf(v, mu, sd, y)
    if v == "precip":
        dry = y < WET
        u = np.where(dry, rng.uniform(0, 1, len(y)) * cdf(v, mu, sd, np.zeros(len(y))), u)
    return u


class Served:
    """EMOS for each variable and NWP-model subset, plus the station PIT maps. Used by the backend.
    For the variables in station_vars, each IMD station's location is served by EMOS fitted on that station's own
    observations, already calibrated there, so the station map is not applied at those locations."""

    def fit(self, df, station_vars=()):
        self.models = {v: {sub: EMOS(v, sub).fit(fit_frame(df, v)) for sub in SUBSETS} for v in VARS}
        self.station = {v: {s: {sub: EMOS(v, sub).fit(g.assign(**{f"obs_{v}": g[f"stn_{v}"]})) for sub in SUBSETS}
                            for s, g in station_rows(df, v).groupby("location") if len(g) >= 200}  # as the test required
                        for v in station_vars}
        self.pit = {}
        return self

    def _own(self, v, location, n):
        """Per row: the station location whose own EMOS serves v there, else ''. location: a name or one per row."""
        own = getattr(self, "station", {}).get(v, {})  # packs fitted before station EMOS have none
        loc = np.broadcast_to(np.asarray("" if location is None else location, dtype=object), (n,))
        return np.where(np.isin(loc, list(own)), loc, "")

    def params(self, X, v, location=None):
        """mu, sd per row using all available NWP models (fallback subset when one is missing); NaN if none."""
        mu, sd = np.full(len(X), np.nan), np.full(len(X), np.nan)
        avail = X[[f"{v}_{s}" for s in SRC]].notna().values
        used = [None] * len(X)
        own = self._own(v, location, len(X))
        for models, rows in [(self.station[v][s], own == s) for s in set(own) - {""}] + [(self.models[v], own == "")]:
            for sub in SUBSETS:
                k = rows & np.all([avail[:, SRC.index(m)] for m in sub], axis=0) & np.isnan(mu)
                if k.any():
                    mu[k], sd[k] = models[sub].params(X[k])
                    for i in np.flatnonzero(k):
                        used[i] = sub
        return mu, sd, used

    def _g(self, v):
        return self.pit.get(v)

    def quantiles(self, v, mu, sd, season, levels, location=None):
        g = self._g(v)
        lv = np.broadcast_to(np.asarray(levels)[None, :], (len(mu), len(levels)))
        p = g.inverse(lv, np.asarray(season)[:, None]) if g else lv
        if g:
            p = np.where((self._own(v, location, len(mu)) == "")[:, None], p, lv)
        return ppf(v, mu[:, None], sd[:, None], p)

    def prob(self, v, mu, sd, season, t, op, location=None):
        F = cdf(v, mu, sd, t)
        g = self._g(v)
        G = np.where(self._own(v, location, len(F)) == "", g.apply(F, season), F) if g else F
        return 1 - G if op == ">=" else G

    def mean(self, v, mu, sd, season, location=None):
        return self.quantiles(v, mu, sd, season, np.linspace(0.005, 0.995, 100), location).mean(axis=1)


# ── verification ───────────────────────────────────────────────────────────────────────────────────────────────
def station_rows(df, v):
    """Rows at the station locations with a station observation, on the window the model is served on."""
    d = window0830(df) if v == "precip" else df
    return d[d.location.isin(list(STATIONS)) & d[f"stn_{v}"].notna()]


def station_climatology(rows, v):
    """Station-day climatology from the station's own earlier record (NOAA ISD years before 2024, +-15 days of the
    date): the fair 'usual weather' baseline at a point. Returns sample arrays per row (None where too few)."""
    from .dataset import station_obs
    from .fetch import HIST
    hist = {}
    for loc, stn in STATIONS.items():
        h = station_obs(stn, HIST)
        h = h[pd.to_datetime(h.date) < "2024-01-01"].dropna(subset=[f"stn_{v}"])
        hist[loc] = (pd.to_datetime(h.date).dt.dayofyear.values, h[f"stn_{v}"].values)
    out = []
    for loc, doy in zip(rows.location.values, pd.to_datetime(rows.date).dt.dayofyear.values):
        hd, hy = hist[loc]
        d = np.abs(hd - doy)
        x = hy[np.minimum(d, 365 - d) <= 15]
        out.append(x if len(x) >= 60 else None)
    return out


def _scores(v, y, q99, probs, clim, base_mask=None):
    """CRPS, median MAE/bias, 80/90% coverage and width, and per-event Brier, BSS vs station climatology, reliability."""
    r = {"n": int(len(y)), "crps": float(M.qs_crps(y, q99, L99).mean()), "mae": float(np.abs(q99[:, 49] - y).mean()),
         "bias": float((q99[:, 49] - y).mean()),
         "coverage80": float(((y >= q99[:, 9]) & (y <= q99[:, 89])).mean()),
         "coverage90": float(((y >= q99[:, 4]) & (y <= q99[:, 94])).mean()),
         "width80": float((q99[:, 89] - q99[:, 9]).mean())}
    if clim is not None:
        r["crps_station_clim"] = float(M.qs_crps(y, clim["q99"], L99).mean())
        r["mae_station_clim"] = float(np.abs(clim["q99"][:, 49] - y).mean())
        r["crpss_vs_station_clim"] = 1 - r["crps"] / r["crps_station_clim"]
    r["events"] = {}
    for ev, (vv, op, t) in EV.items():
        if vv != v:
            continue
        o = (y >= t) if op == ">=" else (y < t)
        p = probs[ev]
        e = {"base_rate": float(o.mean()), "n_events": int(o.sum()), "mean_forecast": float(p.mean()),
             "brier": float(np.mean((p - o) ** 2)), "auc": float(M.roc_auc(p, o)) if 0 < o.sum() < len(o) else None}
        if clim is not None:
            pc = clim["probs"][ev]
            e["bss_vs_station_clim"] = float(1 - e["brier"] / np.mean((pc - o) ** 2))
        bins = np.clip((p * 10).astype(int), 0, 9)
        e["reliability"] = [{"p_mean": float(p[bins == b].mean()), "o_freq": float(o[bins == b].mean()), "n": int((bins == b).sum())}
                            for b in range(10) if (bins == b).sum()]
        e["reliability_error"] = float(sum(x["n"] * (x["p_mean"] - x["o_freq"]) ** 2 for x in e["reliability"]) / len(o))
        r["events"][ev] = e
    return r


def _clim_arrays(samples, v):
    q = np.array([np.quantile(x, L99) if x is not None else np.full(99, np.nan) for x in samples])
    probs = {ev: np.array([((x >= t) if op == ">=" else (x < t)).mean() if x is not None else np.nan for x in samples])
             for ev, (vv, op, t) in EV.items() if vv == v}
    return {"q99": q, "probs": probs}


def _forecast_arrays(v, mu, sd, season, g):
    s = Served()
    s.pit = {v: g} if g else {}
    q = s.quantiles(v, mu, sd, season, L99)
    probs = {ev: s.prob(v, mu, sd, season, t, op) for ev, (vv, op, t) in EV.items() if vv == v}
    return q, probs


def decision_record(rows, mu, sd, y, mask):
    """Track record of the app's field-work decisions (backend/decisions.py, the cost-loss rule) at the stations:
    how often a 'go' day stayed fine, how often a 'wait' day would have been spoiled, and the relative economic value
    at each job's cost/loss ratio. Two-day jobs join the next day's forecast from the same issue time."""
    from backend.decisions import AVOID_AT, JOBS
    d = pd.DataFrame({"location": rows.location.values, "date": pd.to_datetime(rows.date).values, "lead": rows.lead.values,
                      "y": y, "mu": mu, "sd": sd})[mask & ~np.isnan(mu)]
    d["issue"] = d.date - pd.to_timedelta(d.lead, unit="D")
    for t in sorted({j[0] for j in JOBS.values()}):
        d[f"p{t}"] = 1 - cdf("precip", d.mu.values, d.sd.values, t)
    pc = [c for c in d.columns if c.startswith("p") and c[1:2].isdigit()]
    nxt = d[["location", "issue", "lead", "y"] + pc].copy()
    nxt["lead"] -= 1
    m = d.merge(nxt, on=["location", "issue", "lead"], how="left", suffixes=("", "_n"))
    out = {}
    for job, (t, n, cl) in JOBS.items():
        if n == 1:
            risk, spoiled, k = m[f"p{t}"].values, (m.y >= t).values, np.ones(len(m), bool)
        else:
            k = m.y_n.notna().values
            risk = 1 - (1 - m[f"p{t}"].values) * (1 - m[f"p{t}_n"].values)
            spoiled = ((m.y >= t) | (m.y_n >= t)).values
        risk, spoiled = risk[k], spoiled[k]
        go = risk < cl
        base = spoiled.mean()
        cost = np.where(go, spoiled.astype(float), cl)
        e_clim, e_perf = min(cl, base), base * cl
        bins = np.clip((risk * 10).astype(int), 0, 9)
        out[job] = {"spoiling_rain_mm": t, "days_needed": n, "cost_loss": cl, "n": int(k.sum()), "spoil_rate": float(base),
                    "share_go": float(go.mean()), "go_ok": float(1 - spoiled[go].mean()) if go.any() else None,
                    "wait_spoiled": float(spoiled[~go].mean()) if (~go).any() else None,
                    "avoid_spoiled": float(spoiled[risk >= AVOID_AT].mean()) if (risk >= AVOID_AT).any() else None,
                    "share_avoid": float((risk >= AVOID_AT).mean()),
                    "relative_value": float((e_clim - cost.mean()) / (e_clim - e_perf)) if e_clim > e_perf else None,
                    "mean_risk": float(risk.mean()),
                    "reliability": [{"p_mean": float(risk[bins == b].mean()), "o_freq": float(spoiled[bins == b].mean()),
                                     "n": int((bins == b).sum())} for b in range(10) if (bins == b).sum()]}
    return out


def evaluate(df):
    rng = np.random.default_rng(0)
    out = {"note": __doc__.split("Usage")[0].strip(), "variables": {}}
    deploy_u, saved = {}, {}
    for v in VARS:
        t0 = time.time()
        rows = station_rows(df, v)
        ri = rows.index.values
        mu = {sub: np.full(len(rows), np.nan) for sub in SUBSETS[:4]}
        sd = {sub: np.full(len(rows), np.nan) for sub in SUBSETS[:4]}
        for name, tr, te in folds(df.date):
            test = rows.index.isin(df.index[te])
            if not test.any():
                continue
            train = fit_frame(df[tr], v)
            for sub in SUBSETS[:4]:  # all three models, and each two-model fallback
                mu[sub][test], sd[sub][test] = EMOS(v, sub).fit(train).params(rows[test])
        full = SUBSETS[0]
        # clean forward test: trained before 2026, applied to 2026
        chrono = ((pd.to_datetime(rows.date) >= HOLDOUT[0]) & (pd.to_datetime(rows.date) <= HOLDOUT[1])).values
        mu_c, sd_c = np.full(len(rows), np.nan), np.full(len(rows), np.nan)
        if chrono.any():
            m = EMOS(v).fit(fit_frame(df[df.date < HOLDOUT[0]], v))
            mu_c[chrono], sd_c[chrono] = m.params(rows[chrono])
        y = rows[f"stn_{v}"].values
        season = season_of(rows.date)
        loc = rows.location.values
        ok = ~np.isnan(mu[full])
        u = np.full(len(rows), np.nan)
        u[ok] = pit(v, mu[full][ok], sd[full][ok], y[ok], rng)
        deploy_u[v] = (u[ok], season[ok])
        clim_s = station_climatology(rows, v)
        has_clim = np.array([x is not None for x in clim_s])
        clim = _clim_arrays(clim_s, v)
        sub_clim = lambda k: {"q99": clim["q99"][k], "probs": {e: p[k] for e, p in clim["probs"].items()}}
        res = {"rows": int(ok.sum()), "period": [str(rows.date.min())[:10], str(rows.date.max())[:10]]}

        # 1. leave-one-station-out calibration: map fitted at the other stations, applied to the held-out one
        qa, qb = np.full((len(rows), 99), np.nan), np.full((len(rows), 99), np.nan)
        pa = {e: np.full(len(rows), np.nan) for e in clim["probs"]}
        pb = {e: np.full(len(rows), np.nan) for e in clim["probs"]}
        for s in STATIONS:
            te, trm = ok & (loc == s), ok & (loc != s)
            g = PitMap().fit(u[trm], season[trm])
            for (qq, pp, gg) in ((qa, pa, g), (qb, pb, None)):
                q, probs = _forecast_arrays(v, mu[full][te], sd[full][te], season[te], gg)
                qq[te] = q
                for e in pp:
                    pp[e][te] = probs[e]
        k = ok & has_clim
        lv19 = [int(round(x * 100)) - 1 for x in np.round(np.arange(0.05, 0.951, 0.05), 2)]  # 0.05..0.95 within L99
        saved[v] = {"date": pd.to_datetime(rows.date).dt.strftime("%Y-%m-%d").to_numpy("U10"), "location": rows.location.to_numpy("U40"),
                    "lead": rows.lead.values, "raw": qb[:, lv19].astype(np.float32), "cal": qa[:, lv19].astype(np.float32)}
        res["cv_raw"] = _scores(v, y[k], qb[k], {e: p[k] for e, p in pb.items()}, sub_clim(k))
        res["cv_calibrated_loso"] = _scores(v, y[k], qa[k], {e: p[k] for e, p in pa.items()}, sub_clim(k))
        res["by_station"] = {s: {"raw": _scores(v, y[k & (loc == s)], qb[k & (loc == s)], {e: p[k & (loc == s)] for e, p in pb.items()}, sub_clim(k & (loc == s))),
                                 "calibrated": _scores(v, y[k & (loc == s)], qa[k & (loc == s)], {e: p[k & (loc == s)] for e, p in pa.items()}, sub_clim(k & (loc == s)))}
                             for s in STATIONS if (k & (loc == s)).sum() > 100}
        res["by_season"] = {SEASONS[z]: {"raw": _scores(v, y[k & (season == z)], qb[k & (season == z)], {e: p[k & (season == z)] for e, p in pb.items()}, sub_clim(k & (season == z))),
                                         "calibrated": _scores(v, y[k & (season == z)], qa[k & (season == z)], {e: p[k & (season == z)] for e, p in pa.items()}, sub_clim(k & (season == z)))}
                            for z in range(3) if (k & (season == z)).sum() > 100}
        lead = rows.lead.values
        res["by_lead_calibrated"] = {int(L): {"crps": float(M.qs_crps(y[k & (lead == L)], qa[k & (lead == L)], L99).mean()),
                                              "coverage80": float(((y[k & (lead == L)] >= qa[k & (lead == L), 9]) & (y[k & (lead == L)] <= qa[k & (lead == L), 89])).mean())}
                                     for L in sorted(set(lead))}
        # significance of the calibration (daily mean CRPS difference, DM test on dates)
        ca, cb = M.qs_crps(y[k], qa[k], L99), M.qs_crps(y[k], qb[k], L99)
        dd = pd.Series(ca - cb).groupby(rows.date.values[k]).mean()
        lo, hi = M.block_bootstrap_ci(dd.values)
        res["calibrated_minus_raw_crps"] = {"mean": float(dd.mean()), "ci95": [float(lo), float(hi)],
                                            "dm_p": float(M.diebold_mariano(dd.values)[1]), "n_days": int(len(dd))}

        # 2. clean 2026 hold-out: EMOS trained before 2026, map fitted on pre-2026 out-of-sample PITs
        kc = chrono & ~np.isnan(mu_c) & has_clim
        if kc.sum() > 100:
            pre = ok & ~chrono
            g = PitMap().fit(u[pre], season[pre])
            q1, p1 = _forecast_arrays(v, mu_c[kc], sd_c[kc], season[kc], None)
            q2, p2 = _forecast_arrays(v, mu_c[kc], sd_c[kc], season[kc], g)
            res["holdout_2026_raw"] = _scores(v, y[kc], q1, p1, sub_clim(kc))
            res["holdout_2026_calibrated"] = _scores(v, y[kc], q2, p2, sub_clim(kc))

        # 3. a missing model: CRPS of each two-model fallback against all three (uncalibrated, same rows)
        kf = ok & np.all([~np.isnan(mu[s_]) for s_ in SUBSETS[:4]], axis=0)
        res["fallback_crps"] = {"+".join(s_): float(M.qs_crps(y[kf], ppf(v, mu[s_][kf, None], sd[s_][kf, None], L99[None, :]), L99).mean())
                                for s_ in SUBSETS[:4]}

        # 4. the field-work decisions as served (rain is served uncalibrated): cross-validated and 2026 hold-out
        if v == "precip":
            res["decisions"] = decision_record(rows, mu[full], sd[full], y, ok)
            res["decisions_2026"] = decision_record(rows, mu_c, sd_c, y, chrono)

        # 5. extremes: what the calibrated forecast said on the heaviest-rain / hottest days
        if v == "precip":
            big = k & (y >= 64.5)
            res["extremes"] = {"n_days_64_5": int(big.sum()), "obs_mean": float(y[big].mean()),
                               "median_mean": float(qa[big, 49].mean()), "p90_mean": float(qa[big, 89].mean()),
                               "p_35_mean": float(pa["rain_35"][big].mean()), "share_p35_ge_0_3": float((pa["rain_35"][big] >= 0.3).mean()),
                               "p_64_mean": float(pa["heavy_rain_64"][big].mean())}
        res["runtime_s"] = round(time.time() - t0)
        out["variables"][v] = res
        print(f"served {v}: raw CRPS {res['cv_raw']['crps']:.3f} -> calibrated {res['cv_calibrated_loso']['crps']:.3f}, "
              f"cover80 {res['cv_raw']['coverage80']:.2f} -> {res['cv_calibrated_loso']['coverage80']:.2f} ({res['runtime_s']} s)", flush=True)
    # out-of-sample forecasts at the stations as served (calibrated where that verified better), for research.paper_tables
    use = set(calibrate_which(out))
    np.savez_compressed(OOF_DIR / "oof_served_stations.npz", **{f"{v}__{k}": a for v, d in saved.items() for k, a in d.items()
                                                            if k in ("date", "location", "lead")},
                        **{f"{v}__served": (d["cal"] if v in use else d["raw"]) for v, d in saved.items()})
    return out, deploy_u


def figure(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    evs = [("precip", "dry_day", "Dry day (< 1 mm)"), ("precip", "rain_35", "Rain >= 35.5 mm"), ("tmax", "heat_35", "Tmax >= 35 C")]
    fig, ax = plt.subplots(1, 3, figsize=(12, 4))
    for a, (v, ev, title) in zip(ax, evs):
        a.plot([0, 1], [0, 1], color="#999", lw=1, ls="--")
        for key, lab, col in (("cv_raw", "EMOS", "#c08a1e"), ("cv_calibrated_loso", "EMOS + station calibration (LOSO)", "#1f6f8b")):
            rel = [b for b in res["variables"][v][key]["events"][ev]["reliability"] if b["n"] >= 30]
            a.plot([b["p_mean"] for b in rel], [b["o_freq"] for b in rel], "o-", color=col, label=lab, ms=4)
        a.set(xlim=(0, 1), ylim=(0, 1), title=title, xlabel="Forecast probability", ylabel="Observed frequency")
    ax[0].legend(fontsize=8, loc="upper left")
    plt.tight_layout()
    FIGURES.mkdir(exist_ok=True)
    plt.savefig(FIGURES / "served_reliability.png", dpi=150)


def calibrate_which(res):
    """Variables whose leave-one-station-out CRPS improves significantly with the station map (DM p < 0.05)."""
    out = []
    for v, d in res["variables"].items():
        c = d["calibrated_minus_raw_crps"]
        if c["mean"] < 0 and c["dm_p"] < 0.05:
            out.append(v)
    return out


def deploy(df, u_season=None, res=None, dest=None, station_vars=None):
    """Fit the served models on all pairs and, for the variables where it verified better, the PIT maps on the
    stations' out-of-sample PITs; write meta last. dest: a folder for a registry candidate (research.registry);
    default backend/nwp_models (only when no registry decides what is in production). station_vars: variables
    served by each station's own EMOS; default: as in production."""
    from research import served as mod  # pickle by the importable module path, even when run as python -m
    out = dest or MODELS_DIR
    old = MODELS_DIR / "served.pickle"
    prod = pickle.loads(old.read_bytes()) if old.exists() else None
    s = mod.Served().fit(df, tuple(getattr(prod, "station", {})) if station_vars is None else station_vars)
    if u_season is None:  # refit without a new evaluation: keep the maps from the last full evaluation
        s.pit = prod.pit if prod else {}
    else:
        s.pit = {v: mod.PitMap().fit(*u_season[v]) for v in calibrate_which(res)}
    tmp = out / "served.pickle.tmp"
    tmp.write_bytes(pickle.dumps(s))
    os.replace(tmp, out / "served.pickle")
    from .evaluate import rain_target_note
    meta_f = MODELS_DIR / "meta.json"
    meta = json.loads(meta_f.read_text(encoding="utf-8")) if meta_f.exists() else {}
    meta_f = out / "meta.json"
    meta.update({"served": "served.pickle", "deployed": {v: "emos" for v in VARS},
                 "calibration": {v: ("PIT map per season, IMD stations Palakkad, Thrissur, Coimbatore" if v in s.pit else "none (did not verify better)")
                                 + ("; at those three locations, EMOS fitted on the station's own record" if v in s.station else "") for v in VARS},
                 "event_models": {ev: "served distribution" for ev in EVENTS},
                 "trained_through": str(df.date.max().date()), "rain_target": rain_target_note(df), "rain_window": "0830",
                 "refitted_at": dt.datetime.now().isoformat(timespec="seconds")})
    tmp = out / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    os.replace(tmp, meta_f)


def self_check():
    """PIT map on synthetic data: a too-narrow forecast becomes calibrated, probabilities stay consistent."""
    rng = np.random.default_rng(3)
    n = 6000
    y = rng.normal(0, 2, n)
    mu, sd = np.zeros(n), np.ones(n)  # half the true spread
    season = rng.integers(0, 3, n)
    g = PitMap().fit(pit("tmax", mu, sd, y, rng), season)
    s = Served(); s.pit = {"tmax": g}
    q = s.quantiles("tmax", mu, sd, season, np.array([0.1, 0.5, 0.9]))
    cover = ((y >= q[:, 0]) & (y <= q[:, 2])).mean()
    assert 0.76 < cover < 0.84, cover
    p1, p2 = s.prob("tmax", mu, sd, season, 1.0, ">="), s.prob("tmax", mu, sd, season, 2.0, ">=")
    assert (p2 <= p1 + 1e-12).all() and abs(p1.mean() - (y >= 1).mean()) < 0.03
    # rain: a wet-biased forecast is pulled toward the observed dry frequency, and P(>=64.5) <= P(>=35.5) <= P(>=1)
    yr = np.where(rng.random(n) < 0.7, 0.0, rng.gamma(1.0, 10, n))
    mur, sdr = np.full(n, 1.5), np.full(n, 1.5)
    gr = PitMap().fit(pit("precip", mur, sdr, yr, rng), season)
    s.pit["precip"] = gr
    dry = s.prob("precip", mur, sdr, season, 1.0, "<")
    assert abs(dry.mean() - (yr < 1).mean()) < 0.03, (dry.mean(), (yr < 1).mean())
    pr = [s.prob("precip", mur, sdr, season, t, ">=") for t in (1.0, 35.5, 64.5)]
    assert (pr[2] <= pr[1] + 1e-12).all() and (pr[1] <= pr[0] + 1e-12).all()
    # a station's own EMOS serves its location, unmapped; every other location keeps the pooled EMOS and the map
    X = pd.DataFrame({"lead": 1, "clim_mean_tmax": 30.0, "tmax_gfs": 31.0, "tmax_ecmwf": 31.0, "tmax_icon": np.nan}, index=range(2))
    pooled, local = EMOS("tmax", ("gfs", "ecmwf")), EMOS("tmax", ("gfs", "ecmwf"))
    pooled.par, local.par = {1: (np.zeros(3), np.ones(3), np.r_[30.0, 0, 0, 0, 0, 0])}, {1: (np.zeros(3), np.ones(3), np.r_[33.0, 0, 0, 0, 0, 0])}
    s.models, s.station = {"tmax": {("gfs", "ecmwf"): pooled}}, {"tmax": {"Palakkad": {("gfs", "ecmwf"): local}}}
    m_, s_, used = s.params(X, "tmax", np.array(["Palakkad", "Alathur"], dtype=object))
    assert list(m_) == [33.0, 30.0] and used == [("gfs", "ecmwf")] * 2, (m_, used)
    assert list(s.params(X, "tmax")[0]) == [30.0, 30.0]  # no location: pooled everywhere, as before
    q2 = s.quantiles("tmax", m_, s_, np.zeros(2, int), np.array([0.1, 0.9]), np.array(["Palakkad", "Alathur"], dtype=object))
    raw = ppf("tmax", m_[:, None], s_[:, None], np.array([[0.1, 0.9]]))
    assert np.allclose(q2[0], raw[0]) and not np.allclose(q2[1], raw[1])  # the map widens only the pooled location


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--deploy", action="store_true", help="refit and deploy only (keeps the calibration maps)")
    ap.add_argument("--station-emos", action="store_true", help="with --deploy: the station locations take their own "
                    "station's EMOS for STATION_EMOS (a method change, not a refit)")
    a = ap.parse_args(argv)
    self_check()
    df = pd.read_csv(PAIRS, parse_dates=["date"]).reset_index(drop=True)
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    from . import registry
    if a.deploy:
        sv = STATION_EMOS if a.station_emos else None
        if registry.PROD.exists():  # the registry decides what farmers get: a refit is only a candidate
            note = ("station EMOS for " + ", ".join(STATION_EMOS) + " at the station locations (served --deploy --station-emos)"
                    if a.station_emos else "refit, station maps kept (served --deploy)")
            print("candidate", registry.candidate_from(df, note=note, station_vars=sv))
        else:
            deploy(df, station_vars=sv)
        return
    res, u = evaluate(df)
    from .evaluate import _finite
    json.dump(_finite(res), open(RESULTS / "served.json", "w", encoding="utf-8"), indent=1, allow_nan=False)
    figure(res)
    if registry.PROD.exists():
        v = registry.candidate_from(df, u, res, note="re-evaluated and refitted (served)")
        print(f"served forecast evaluated; candidate {v} (python -m research.registry evaluate {v})")
    else:
        deploy(df, u, res)
        print("served forecast evaluated and deployed; calibrated:", calibrate_which(res))


if __name__ == "__main__":
    main()
