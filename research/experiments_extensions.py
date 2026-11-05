"""Two extensions of the served forecast, tested on the frozen paper data at the three IMD stations exactly as the served
forecast is tested (research/served.py: blocked cross-validation, and the clean 2026 hold-out trained before 2026):

1. Station-specific EMOS: for each station, EMOS fitted on that station's own observations. The served forecast is EMOS
   fitted on ERA5 (temperature) or IMD gridded rain at all locations, plus for temperature the station map. Two maps in
   cross-validation: fitted at the other two stations ('served', the paper's leave-one-station-out test, what a
   location without a station gets), and fitted at all three stations outside the test block ('served_map_all', as
   deployed at a station location, which also learns from its own station). The 2026 hold-out map uses all three
   stations' pre-2026 data, as deployed.
2. Rain with a censored, shifted gamma distribution (research.csgd), trained like the served rain EMOS on IMD gridded
   rain on the 08:30 window and scored against the station gauges.

99-quantile CRPS, 80% central interval (temperature) and dry-day Brier score (rain); paired daily CRPS differences with
Diebold-Mariano tests, Holm-adjusted over all comparisons. Exploratory: the paper's frozen results are unchanged.

Usage: python -m research.experiments_extensions    writes research/results/runs/extensions.json
"""
import json
import time

import numpy as np
import pandas as pd

from . import metrics as M
from .config import HOLDOUT, REPO, RESULTS, STATIONS
from .csgd import CSGD
from .emos import EMOS, ppf
from .evaluate import fit_frame, folds
from .paper_tables import holm
from .served import L99, PitMap, _forecast_arrays, pit, season_of, station_rows

DATA = REPO / "research" / "datasets" / "paper_v1" / "pairs.csv.gz"
MIN_LOCAL_ROWS = 200  # a station's own training rows needed for its EMOS (6 leads)


def own_truth(rows, v):
    f = rows.copy()
    f[f"obs_{v}"] = f[f"stn_{v}"]
    return f


def scores(v, y, q):
    k = ~np.isnan(q[:, 0]) & ~np.isnan(y)
    out = {"n": int(k.sum()), "crps": float(M.qs_crps(y[k], q[k], L99).mean())}
    if v == "precip":
        p_dry = np.array([np.interp(1.0, qq, L99, left=0.0, right=1.0) for qq in q[k]])
        out["brier_dry_day"] = float(((p_dry - (y[k] < 1.0)) ** 2).mean())
    else:
        out["coverage80"] = float(((y[k] >= q[k, 9]) & (y[k] <= q[k, 89])).mean())
    return out


def compare(y, qa, qb, dates):
    """Candidate a minus served b: mean daily CRPS difference (negative is better), 95% block-bootstrap CI, DM test."""
    k = ~np.isnan(qa[:, 0]) & ~np.isnan(qb[:, 0]) & ~np.isnan(y)
    d = pd.Series(M.qs_crps(y[k], qa[k], L99) - M.qs_crps(y[k], qb[k], L99)).groupby(dates[k]).mean()
    lo, hi = M.block_bootstrap_ci(d.values)
    return {"mean_diff": float(d.mean()), "ci95": [float(lo), float(hi)], "dm_p": float(M.diebold_mariano(d.values)[1]),
            "n_days": int(len(d))}


def run(df, v):
    rows = station_rows(df, v)
    y, loc, season = rows[f"stn_{v}"].values, rows.location.values, season_of(rows.date)
    dates = pd.to_datetime(rows.date).values
    n = len(rows)
    mu, sd = np.full(n, np.nan), np.full(n, np.nan)
    served_q, local_q, csgd_q = (np.full((n, len(L99)), np.nan) for _ in range(3))
    for _, tr, te in folds(df.date):
        test = rows.index.isin(df.index[te])
        if not test.any():
            continue
        mu[test], sd[test] = EMOS(v).fit(fit_frame(df[tr], v)).params(rows[test])
        train = rows.index.isin(df.index[tr])
        for s in STATIONS:
            a, b = train & (loc == s), test & (loc == s)
            if a.sum() >= MIN_LOCAL_ROWS and b.any():
                ml, sl = EMOS(v).fit(own_truth(rows[a], v)).params(rows[b])
                local_q[b] = ppf(v, ml[:, None], sl[:, None], L99[None, :])
        if v == "precip":
            csgd_q[test] = CSGD().fit(fit_frame(df[tr], v)).predict(rows[test], L99)
    ok = ~np.isnan(mu)
    u = np.full(n, np.nan)
    u[ok] = pit(v, mu[ok], sd[ok], y[ok], np.random.default_rng(0))
    for s in STATIONS:  # the served forecast: station map from the other stations (temperature), raw EMOS (rain)
        t, other = ok & (loc == s), ok & (loc != s)
        served_q[t] = _forecast_arrays(v, mu[t], sd[t], season[t], PitMap().fit(u[other], season[other]) if v != "precip" else None)[0]
    all_q = np.full((n, len(L99)), np.nan)  # the map as deployed at a station: all stations, outside the test block
    if v != "precip":
        for _, tr, te in folds(df.date):
            t, a = ok & rows.index.isin(df.index[te]), ok & rows.index.isin(df.index[tr])
            if t.any():
                all_q[t] = _forecast_arrays(v, mu[t], sd[t], season[t], PitMap().fit(u[a], season[a]))[0]

    hold = ((dates >= np.datetime64(HOLDOUT[0])) & (dates <= np.datetime64(HOLDOUT[1])))
    pre = df[df.date < HOLDOUT[0]]
    mh, sh = EMOS(v).fit(fit_frame(pre, v)).params(rows[hold])
    g = PitMap().fit(u[ok & ~hold], season[ok & ~hold]) if v != "precip" else None
    served_h = np.full((n, len(L99)), np.nan)
    served_h[hold] = _forecast_arrays(v, mh, sh, season[hold], g)[0]
    local_h, csgd_h = np.full((n, len(L99)), np.nan), np.full((n, len(L99)), np.nan)
    before = dates < np.datetime64(HOLDOUT[0])
    for s in STATIONS:
        a, b = before & (loc == s), hold & (loc == s)
        if a.sum() >= MIN_LOCAL_ROWS and b.any():
            ml, sl = EMOS(v).fit(own_truth(rows[a], v)).params(rows[b])
            local_h[b] = ppf(v, ml[:, None], sl[:, None], L99[None, :])
    if v == "precip":
        csgd_h[hold] = CSGD().fit(fit_frame(pre, v)).predict(rows[hold], L99)

    res = {"rows": int(ok.sum())}
    for period, qs, mask in (("cv", (served_q, local_q, csgd_q), ok), ("holdout_2026", (served_h, local_h, csgd_h), hold)):
        sq, lq, cq = (np.where(mask[:, None], q, np.nan) for q in qs)
        r = {"served": scores(v, y, sq), "station_emos": scores(v, y, lq), "station_emos_vs_served": compare(y, lq, sq, dates)}
        r["by_station"] = {s: {"served": scores(v, y[loc == s], sq[loc == s]), "station_emos": scores(v, y[loc == s], lq[loc == s])}
                           for s in STATIONS}
        if period == "cv" and v != "precip":
            aq = np.where(mask[:, None], all_q, np.nan)
            r["served_map_all"] = scores(v, y, aq)
            r["station_emos_vs_served_map_all"] = compare(y, lq, aq, dates)
            for s in STATIONS:
                r["by_station"][s]["served_map_all"] = scores(v, y[loc == s], aq[loc == s])
        if v == "precip":
            r["csgd"] = scores(v, y, cq)
            r["csgd_vs_served"] = compare(y, cq, sq, dates)
        res[period] = r
    return res


def main():
    t0 = time.time()
    df = pd.read_csv(DATA, parse_dates=["date"]).reset_index(drop=True)
    out = {"note": __doc__.split("Usage")[0].strip(), "data": str(DATA.relative_to(REPO)).replace("\\", "/"), "variables": {}}
    for v in ("tmax", "tmin", "precip"):
        out["variables"][v] = run(df, v)
        r = out["variables"][v]
        for period in ("cv", "holdout_2026"):
            c = r[period]["station_emos_vs_served"]
            line = f"{v} {period}: served {r[period]['served']['crps']:.3f}, station EMOS {r[period]['station_emos']['crps']:.3f} ({c['mean_diff']:+.3f}, p {c['dm_p']:.2g})"
            if "served_map_all" in r[period]:
                c3 = r[period]["station_emos_vs_served_map_all"]
                line += f"; served, map from all stations {r[period]['served_map_all']['crps']:.3f} (station EMOS {c3['mean_diff']:+.3f}, p {c3['dm_p']:.2g})"
            if v == "precip":
                c2 = r[period]["csgd_vs_served"]
                line += f"; CSGD {r[period]['csgd']['crps']:.3f} ({c2['mean_diff']:+.3f}, p {c2['dm_p']:.2g})"
            print(line, f"[{time.time() - t0:.0f} s]", flush=True)
    p = {f"{v} {per} {kind}": out["variables"][v][per][kind]["dm_p"] for v in out["variables"] for per in ("cv", "holdout_2026")
         for kind in ("station_emos_vs_served", "station_emos_vs_served_map_all", "csgd_vs_served") if kind in out["variables"][v][per]}
    out["holm_adjusted_p"] = holm(p)
    out["runtime_s"] = round(time.time() - t0)
    f = RESULTS / "runs" / "extensions.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("written", f)


if __name__ == "__main__":
    main()
