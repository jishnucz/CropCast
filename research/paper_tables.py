"""Analyses for the paper that reuse the saved out-of-fold forecasts (research.evaluate -> raw/oof_stations.npz).

1. Official forecast comparison. The IMD district forecast that farmers receive (printed in KAU agromet bulletins,
   research.fetch_bulletins) against our post-processed forecast and the raw models, for the same location, valid date
   and lead day, scored against the IMD station, IMD gridded rain and ERA5. The bulletin is a single value, so its
   CRPS equals its absolute error; ours is scored both as a median (MAE, like for like) and as a distribution (CRPS).
2. Point-scale recalibration. Our forecasts are trained on grid-box truth, so their spread is too narrow for a point.
   A two-parameter correction (median shift/scale by OLS, then a spread factor chosen by CRPS) is fitted on the other
   stations and tested on the held-out one (leave-one-station-out), i.e. as it would work at a farm with no station.

Usage: python -m research.paper_tables      Writes research/results/paper_tables.json and paper_tables.md
"""
import json

import numpy as np
import pandas as pd
from scipy import stats

from . import metrics as M
from .config import DATA_DIR, HOLDOUT, MODELS_DIR, OOF_DIR, PAIRS, RESULTS, VARS
from .evaluate import LV, _finite

BULLETINS = DATA_DIR / "kau_bulletin_forecasts.csv"
KEY = ["location", "date", "lead"]
RAIN_EVENTS = {"rain_day_2.5": 2.5, "rain_35": 35.5, "heavy_rain_64": 64.5}  # IMD rainy day; heavy; very heavy


def load():
    z = np.load(OOF_DIR / "oof_stations.npz")
    idx = pd.DataFrame({"date": pd.to_datetime(z["date"]), "location": z["location"], "lead": z["lead"]})
    q = {k: z[k] for k in z.files if "__" in k}
    # Rain on the gauges' 08:30-08:30 window, from IMD-trained models (research.rain_truth: out-of-fold to 2025, then the
    # clean 2026 hold-out). The calendar-day ERA5-trained rain forecasts are not used against gauges or bulletins:
    # their window differs from the truth's by 8.5 hours.
    rain_raw = np.full(len(idx), np.nan)
    f = OOF_DIR / "oof_rain0830_stations.npz"
    for k in [k for k in q if k.startswith("precip__")]:
        q[k] = np.full_like(q[k], np.nan)
    if f.exists():
        r = np.load(f)
        ri = pd.DataFrame({"date": pd.to_datetime(r["date"]), "location": r["location"], "lead": r["lead"], "j": np.arange(len(r["date"]))})
        pos = idx.reset_index().merge(ri, on=KEY)
        for k in [k for k in r.files if k.startswith("precip__")]:
            a = np.full((len(idx), len(LV)), np.nan, dtype=np.float32)
            a[pos["index"].values] = r[k][pos.j.values]
            q[k] = a
        rain_raw[pos["index"].values] = r["raw_mean"][pos.j.values]
    pairs = pd.read_csv(PAIRS, parse_dates=["date"],
                        usecols=KEY + [f"obs_{v}" for v in VARS] + [f"stn_{v}" for v in VARS] + ["imd_precip"]
                        + [f"{v}_{s}" for v in VARS for s in ("gfs", "ecmwf", "icon")]
                        + [f"precip0830_{s}" for s in ("gfs", "ecmwf", "icon")])
    df = idx.merge(pairs, on=KEY, how="left")
    assert len(df) == len(idx), "out-of-fold rows do not match pairs"
    df["raw_mean_precip0830"] = rain_raw
    # the forecast the app serves (research.served: EMOS, station-calibrated where that verified better), out of sample
    f = OOF_DIR / "oof_served_stations.npz"
    if f.exists():
        z = np.load(f)
        for v in VARS:
            if f"{v}__served" not in z.files:
                continue
            si = pd.DataFrame({"date": pd.to_datetime(z[f"{v}__date"]), "location": z[f"{v}__location"], "lead": z[f"{v}__lead"],
                               "j": np.arange(len(z[f"{v}__date"]))})
            pos = idx.reset_index().merge(si, on=KEY)
            a = np.full((len(idx), len(LV)), np.nan, dtype=np.float32)
            a[pos["index"].values] = z[f"{v}__served"][pos.j.values]
            q[f"{v}__served"] = a
    return df, q


def _dm(a, b, dates):
    """Daily mean difference a-b (negative = a better), bootstrap CI and Diebold-Mariano p."""
    d = pd.Series(a - b).groupby(dates).mean()
    lo, hi = M.block_bootstrap_ci(d.values)
    return {"mean_diff": float(d.mean()), "ci95": [float(lo), float(hi)], "dm_p": float(M.diebold_mariano(d.values)[1]),
            "n_days": int(len(d))}


def _cat(fc_yes, ob):
    """2x2 scores for a yes/no forecast: hit rate, false alarm ratio, Peirce skill score, Heidke skill score."""
    a, b = (fc_yes & ob).sum(), (fc_yes & ~ob).sum()
    c, d = (~fc_yes & ob).sum(), (~fc_yes & ~ob).sum()
    n = a + b + c + d
    pod = a / (a + c) if a + c else np.nan
    pofd = b / (b + d) if b + d else np.nan
    exp = ((a + b) * (a + c) + (c + d) * (b + d)) / n if n else np.nan
    return {"events": int(a + c), "forecast_yes": int(a + b), "hit_rate": float(pod),
            "false_alarm_ratio": float(b / (a + b)) if a + b else None, "peirce": float(pod - pofd),
            "heidke": float((a + d - exp) / (n - exp)) if n != exp else None}


RAIN_METHODS = ("mos", "emos", "lgbm", "qrnn", "transformer")


def station_rain(df, q):
    """Rain at the stations on the gauges' own 08:30-08:30 IST window: the IMD-trained models of research.rain_truth
    (out of fold to 2025, then the clean 2026 hold-out), the raw ensemble on the same window and ERA5 climatology of
    daily totals. Replaces the calendar-day rain of metrics.json vs_station, whose window differs from the gauge's by
    8.5 h (docs/audit/Q_current_state_audit.md, risk 7)."""
    clim = np.load(OOF_DIR / "oof_stations.npz")["precip__climatology"].astype(float)  # same row order as df (load())
    raw = np.quantile(df[[f"precip0830_{s}" for s in ("gfs", "ecmwf", "icon")]].values, LV, axis=1).T
    y = df.stn_precip.values
    out = {}
    for name, period in (("cv", df.date < HOLDOUT[0]), ("holdout_2026", (df.date >= HOLDOUT[0]) & (df.date <= HOLDOUT[1]))):
        k = period.values & ~np.isnan(y) & ~np.isnan(q["precip__emos"][:, 0]) & ~np.isnan(raw[:, 0])
        fc = {m: q[f"precip__{m}"][k].astype(float) for m in RAIN_METHODS} | {"raw_ens": raw[k], "climatology": clim[k]}
        crps = {m: M.qs_crps(y[k], f, LV) for m, f in fc.items()}
        dates = df.date.values[k]
        out[name] = {"period": [str(df.date[k].min().date()), str(df.date[k].max().date())], "rows": int(k.sum()),
                     "days": int(pd.Series(dates).nunique()),
                     "scores": {m: {"crps": float(c.mean()), "mae": float(np.abs(fc[m][:, 9] - y[k]).mean()),
                                    "bias": float((fc[m][:, 9] - y[k]).mean()),
                                    "coverage90": float(((y[k] >= fc[m][:, 0]) & (y[k] <= fc[m][:, 18])).mean())}
                                for m, c in crps.items()},
                     "emos_vs": {m: _dm(crps["emos"], crps[m], dates) for m in crps if m != "emos"}}
    return out


def official_comparison(df, q, ours):
    if not BULLETINS.exists():
        return {"note": "no bulletin file; run python -m research.fetch_bulletins"}
    b = pd.read_csv(BULLETINS, parse_dates=["date", "issued"]).rename(columns={"rain": "precip"})
    m = df.reset_index().merge(b[KEY + VARS].rename(columns={v: f"imd_fc_{v}" for v in VARS}), on=KEY)
    out = {"note": "IMD medium-range district forecast as printed in KAU agromet advisory bulletins (English, Palakkad and "
                   "Thrissur). Matched to our out-of-fold forecast for the same location, valid date and lead day.",
           "bulletins": int(b.issued.nunique()), "matched_rows": int(len(m)),  # "bulletins" counts issue dates (211); there are 350 bulletins
           "period": [str(m.date.min().date()), str(m.date.max().date())] if len(m) else None, "truth": {}}
    if m.empty:
        return out
    truths = {"station": "stn_{v}", "imd_gridded": "imd_{v}", "era5": "obs_{v}"}  # ERA5 rain is calendar-day: skipped
    for tname, col in truths.items():
        res = {}
        for v in VARS:
            c = col.format(v=v)
            if c not in m or (v == "precip" and tname == "era5"):  # ERA5 rain is a calendar-day total
                continue
            k = m[c].notna().values & m[f"imd_fc_{v}"].notna().values & ~np.isnan(q[f"{v}__{ours[v]}"][m["index"].values, 0])
            if v == "precip":  # the raw-model rain on the 08:30 window must exist too, so all three are scored on the same days
                k &= m.raw_mean_precip0830.notna().values
            if k.sum() < 30:
                continue
            g, y = m[k], m[c].values[k]
            qo = q[f"{v}__{ours[v]}"][g["index"].values]
            raw = (g.raw_mean_precip0830.values if v == "precip"
                   else g[[f"{v}_{s}" for s in ("gfs", "ecmwf", "icon")]].mean(axis=1).values)
            err = {"imd_official": np.abs(g[f"imd_fc_{v}"].values - y), "ours_median": np.abs(qo[:, len(LV) // 2] - y),
                   "raw_mean": np.abs(raw - y)}
            crps_ours = M.qs_crps(y, qo, LV)
            r = {"n": int(k.sum()), "n_days": int(g.date.nunique()), "locations": sorted(g.location.unique().tolist()),
                 "mae": {n: float(e.mean()) for n, e in err.items()},
                 "bias": {"imd_official": float((g[f"imd_fc_{v}"].values - y).mean()),
                          "ours_median": float((qo[:, len(LV) // 2] - y).mean()), "raw_mean": float((raw - y).mean())},
                 "crps": {"imd_official": float(err["imd_official"].mean()), "ours": float(crps_ours.mean())},
                 "mae_by_lead": {int(L): {n: float(e[(g.lead == L).values].mean()) for n, e in err.items()}
                                 for L in sorted(g.lead.unique())},
                 "ours_median_vs_official": _dm(err["ours_median"], err["imd_official"], g.date.values),
                 "ours_crps_vs_official": _dm(crps_ours, err["imd_official"], g.date.values)}
            if v == "precip":
                r["events"] = {}
                for ev, t in RAIN_EVENTS.items():
                    ob = y >= t
                    p = M.prob_exceed(qo, LV, t, ">=")
                    r["events"][ev] = {"imd_official": _cat(g.imd_fc_precip.values >= t, ob),
                                       "ours_p>=0.5": _cat(p >= 0.5, ob),
                                       "ours_best_threshold": max(({"p": float(pt), **_cat(p >= pt, ob)}
                                                                   for pt in (0.1, 0.2, 0.3, 0.4, 0.5)),
                                                                  key=lambda x: x["peirce"] if np.isfinite(x["peirce"]) else -9),
                                       "raw_mean": _cat(raw >= t, ob)}
            res[v] = r
        out["truth"][tname] = res
    return out


def holm(pvals):
    """Holm-Bonferroni adjusted p-values for a dict name -> p (controls the family-wise error rate)."""
    items = sorted(((p, k) for k, p in pvals.items() if p is not None and np.isfinite(p)))
    m, out, run = len(items), {}, 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def block_sensitivity(df, q, ours):
    """Is 'ours beats raw / EMOS at the stations' robust to the bootstrap block length and the DM lag (7/14/30 days)?
    Monsoon spells can last longer than a week, so a 7-day block may understate the uncertainty."""
    out = {}
    for v in VARS:
        c = f"stn_{v}"
        for ref in ("raw_ens", "emos"):
            a, b = q.get(f"{v}__{ours[v]}"), q.get(f"{v}__{ref}")
            if a is None or b is None:
                continue
            k = df[c].notna().values & ~np.isnan(a[:, 0]) & ~np.isnan(b[:, 0])
            if k.sum() < 30:
                continue
            y = df[c].values[k]
            d = pd.Series(M.qs_crps(y, a[k], LV) - M.qs_crps(y, b[k], LV)).groupby(df.date.values[k]).mean().values
            out[f"{v}: {ours[v]} vs {ref}"] = {
                str(L): {"ci95": [float(x) for x in M.block_bootstrap_ci(d, block=L)], "dm_p": float(M.diebold_mariano(d, lag=L)[1])}
                for L in (7, 14, 30)} | {"mean_diff": float(d.mean()), "n_days": int(len(d))}
    return out


OPERATIONS = {  # field operation: (rain that spoils it, on the 08:30-08:30 day of the operation)
    "spraying": 5.0,            # most of a spray washes off with ~5 mm within a day
    "sun_drying": 2.5,          # IMD rainy-day threshold: harvested grain gets wet
    "fertiliser_topdress": 35.5,  # heavy rain washes top-dressed urea away
}
RATIOS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]


def _expense(act, event, a):
    """Mean expense per day for cost a (protect / postpone) and loss 1 (operation spoiled)."""
    return float(np.mean(np.where(act, a, np.where(event, 1.0, 0.0))))


def decision_value(df, q, ours):
    """Cost-loss simulation on station truth: the farmer postpones the operation when the forecast says rain.
    Ours: postpone when P(rain >= t) >= a (the optimal rule for a calibrated forecast, fixed in advance, so nothing
    is tuned on the test data). Official IMD forecast and raw-model mean: postpone when their single value >= t.
    Relative value 1 = as good as a perfect forecast, 0 = no better than always or never postponing (climatology).
    This is a simulation with stylised costs, not a measured farm benefit."""
    if not BULLETINS.exists():
        return {}
    b = pd.read_csv(BULLETINS, parse_dates=["date", "issued"]).rename(columns={"rain": "precip"})
    m = df.reset_index().merge(b[KEY + ["precip"]].rename(columns={"precip": "imd_fc"}), on=KEY)
    qa = q.get(f"precip__{ours['precip']}")
    if qa is None or m.empty:
        return {}
    k = m.stn_precip.notna().values & ~np.isnan(qa[m["index"].values, 0]) & m.raw_mean_precip0830.notna().values
    m = m[k]
    y, qq = m.stn_precip.values, qa[m["index"].values]
    out = {"note": " ".join(decision_value.__doc__.split()), "n": int(len(m)), "n_days": int(m.date.nunique()),
           "operations": {}}
    for op, t in OPERATIONS.items():
        ev = y >= t
        p = M.prob_exceed(qq, LV, t, ">=")
        base = ev.mean()
        res = {"threshold_mm": t, "event_rate": float(base), "value": {}}
        for a in RATIOS:
            e_clim, e_perf = min(a, base), base * a
            row = {}
            for name, act in (("ours", p >= a), ("imd_official", m.imd_fc.values >= t),
                              ("raw_mean", m.raw_mean_precip0830.values >= t)):
                e = _expense(act, ev, a)
                row[name] = float((e_clim - e) / (e_clim - e_perf)) if e_clim > e_perf else None
            res["value"][str(a)] = row
        out["operations"][op] = res
    return out


def _recal_fit(qs, y, rain=False):
    med = qs[:, len(LV) // 2]
    if rain:  # no shift for rain: a constant would lift dry-day quantiles above 0 mm and miss every dry day
        a, b = 0.0, float(med @ y / max(med @ med, 1e-9))
    else:
        a, b = np.linalg.lstsq(np.column_stack([np.ones(len(y)), med]), y, rcond=None)[0]
    dev = qs - med[:, None]
    ks = np.arange(0.6, 3.01, 0.05)
    k = ks[np.argmin([M.qs_crps(y, (a + b * med)[:, None] + kk * dev, LV).mean() for kk in ks])]
    return a, b, k


def _recal_apply(qs, a, b, k, v):
    med = qs[:, len(LV) // 2]
    out = np.sort((a + b * med)[:, None] + k * (qs - med[:, None]), axis=1)
    return np.clip(out, 0, None) if v == "precip" else out


def point_recalibration(df, q, ours):
    out = {"note": "Leave-one-station-out: correction fitted on the other stations, scored on the held-out one.", "by_var": {}}
    for v in VARS:
        c = f"stn_{v}"
        qs_all = q[f"{v}__{ours[v]}"]
        has = df[c].notna().values & ~np.isnan(qs_all[:, 0])
        stations = sorted(df.location[has].unique())
        if len(stations) < 2:
            continue
        res = {}
        for s in stations:
            tr = (df.location != s).values & has
            te = (df.location == s).values & has
            a, b, k = _recal_fit(qs_all[tr], df[c].values[tr], rain=v == "precip")
            y, qb = df[c].values[te], qs_all[te]
            qa = _recal_apply(qb, a, b, k, v)
            cov = lambda qq: float(((y >= qq[:, 0]) & (y <= qq[:, -1])).mean())
            cb, ca = M.qs_crps(y, qb, LV), M.qs_crps(y, qa, LV)
            res[s] = {"n": int(te.sum()), "params": {"shift": float(a), "slope": float(b), "spread_factor": float(k)},
                      "crps_before": float(cb.mean()), "crps_after": float(ca.mean()),
                      "coverage90_before": cov(qb), "coverage90_after": cov(qa),
                      "after_vs_before": _dm(ca, cb, df.date.values[te])}
        out["by_var"][v] = {"method": ours[v], "stations": res}
    return out


def _md(tables):
    """Paper-ready markdown from the JSON (numbers only from the computed results)."""
    L = ["# Paper tables (generated by research.paper_tables; do not edit by hand)", ""]
    nan = lambda x: {k: nan(v) for k, v in x.items()} if isinstance(x, dict) else [nan(v) for v in x] \
        if isinstance(x, list) else float("nan") if x is None else x  # missing values print as nan, never crash
    met, tables = nan(json.load(open(RESULTS / "metrics.json", encoding="utf-8"))), nan(tables)
    for key, title in (("vs_station", "Station verification, blocked cross-validation"),
                       ("chronological_2026_vs_station", "Clean 2026 hold-out (trained to 2025), against stations")):
        s = met.get(key)
        if not s:
            continue
        L += [f"## {title}", f"Period {s['period'][0]} to {s['period'][1]}; stations {', '.join(s.get('locations', []))}; "
              f"days {s['n_days']}. Temperature only: rain at the stations is in the gauge-window table below.", "",
              "| Variable | Method | CRPS | MAE | Bias | 90% coverage | CRPSS vs ERA5 clim |", "|---|---|---|---|---|---|---|"]
        for v, d in s["scores"].items():
            if v == "precip":  # calendar-day forecasts against 24 h gauge totals to 08:30 IST: different windows
                continue
            for mth in ("climatology", "raw_ecmwf", "raw_ens", "mos", "emos", "lgbm", "qrnn", "transformer"):
                if mth in d:
                    r = d[mth]
                    L.append(f"| {v} | {mth} | {r['crps']:.3f} | {r['mae']:.3f} | {r['bias']:+.2f} | "
                             f"{r['coverage90']:.2f} | {r['crpss_vs_clim']:+.3f} |")
        L.append("")
    for per, d in tables.get("station_rain_0830", {}).items():
        label = {"cv": "out of fold (blocked CV)", "holdout_2026": "clean 2026 hold-out (trained to 2025)"}[per]
        L += [f"## Rain at the stations on the gauge window (08:30-08:30 IST), {label}",
              f"Period {d['period'][0]} to {d['period'][1]}; {d['days']} days, {d['rows']} station rows. IMD-trained models "
              "(research.rain_truth), the raw ensemble on the same window, ERA5 1991-2020 climatology of daily totals. "
              "EMOS minus method: daily mean CRPS difference (negative = EMOS better), block-bootstrap 95% CI, DM p.", "",
              "| Method | CRPS | MAE | Bias | 90% coverage | EMOS minus method (95% CI) | DM p |", "|---|---|---|---|---|---|---|"]
        for m in ("climatology", "raw_ens", "mos", "emos", "lgbm", "qrnn", "transformer"):
            r, c = d["scores"][m], d["emos_vs"].get(m)
            cmp = "– | –" if c is None else f"{c['mean_diff']:+.3f} ({c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}) | {c['dm_p']:.3f}"
            L.append(f"| {m} | {r['crps']:.3f} | {r['mae']:.3f} | {r['bias']:+.2f} | {r['coverage90']:.2f} | {cmp} |")
        L.append("")
    oc = tables["official_comparison"]
    if oc.get("truth"):
        L += ["## Our forecast vs the official IMD district forecast (KAU bulletins)",
              f"{oc['bulletins']} bulletins, {oc['matched_rows']} matched forecast days, {oc['period'][0]} to {oc['period'][1]}.", "",
              "| Truth | Variable | n | MAE official | MAE ours (median) | MAE raw mean | CRPS ours | ours-official (95% CI) | DM p |",
              "|---|---|---|---|---|---|---|---|---|"]
        for t, d in oc["truth"].items():
            for v, r in d.items():
                s = r["ours_median_vs_official"]
                L.append(f"| {t} | {v} | {r['n']} | {r['mae']['imd_official']:.2f} | {r['mae']['ours_median']:.2f} | "
                         f"{r['mae']['raw_mean']:.2f} | {r['crps']['ours']:.2f} | {s['mean_diff']:+.2f} "
                         f"({s['ci95'][0]:+.2f}, {s['ci95'][1]:+.2f}) | {s['dm_p']:.3f} |")
        L.append("")
        for t, d in oc["truth"].items():
            if "precip" in d and "events" in d["precip"]:
                L += [f"Rain events vs {t} (hit rate / false alarm ratio / Peirce skill):", ""]
                for ev, e in d["precip"]["events"].items():
                    f = lambda x: f"{x['hit_rate']:.2f} / {x['false_alarm_ratio']:.2f} / {x['peirce']:+.2f}"
                    L.append(f"- {ev} ({e['imd_official']['events']} events): official {f(e['imd_official'])}; "
                             f"ours p>=0.5 {f(e['ours_p>=0.5'])}; ours best threshold p>={e['ours_best_threshold']['p']} "
                             f"{f(e['ours_best_threshold'])}; raw mean {f(e['raw_mean'])}")
                L.append("")
    dv = tables.get("decision_value") or {}
    if dv.get("operations"):
        L += ["## Decision value (simulation on station rain; relative economic value)", dv["note"], "",
              "| Operation | Rain that spoils it | Cost/loss | Ours | Official IMD | Raw models |", "|---|---|---|---|---|---|"]
        for op, r in dv["operations"].items():
            for a, row in r["value"].items():
                fv = lambda x: "–" if x is None or x != x else f"{x:+.2f}"
                L.append(f"| {op} | {r['threshold_mm']} mm | {a} | {fv(row['ours'])} | {fv(row['imd_official'])} | {fv(row['raw_mean'])} |")
        L.append("")
    if tables.get("holm_adjusted_p"):
        L += ["## Holm-adjusted p-values (main tests)", ""] + \
             [f"- {k}: {v:.3g}" for k, v in sorted(tables["holm_adjusted_p"].items(), key=lambda kv: kv[1])] + [""]
    sv_f = RESULTS / "served.json"
    if sv_f.exists():
        sv = nan(json.load(open(sv_f, encoding="utf-8")))
        L += ["## The served forecast at the stations (EMOS; station PIT calibration where it verified better)",
              "Out of sample: blocked CV with the PIT map fitted leave-one-station-out ('calibrated'), and the clean 2026 hold-out "
              "(EMOS trained before 2026, map fitted on pre-2026 PITs). Baseline: the station's own climatology from NOAA ISD "
              "years before 2024 (+-15 days of the date). Coverage nominal 0.80 / 0.90.", "",
              "| Variable | Set | n | CRPS | CRPS station clim | CRPSS vs station clim | MAE | Bias | 80% cover | 90% cover |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for v, d in sv["variables"].items():
            for k in ("cv_raw", "cv_calibrated_loso", "holdout_2026_raw", "holdout_2026_calibrated"):
                r = d.get(k)
                if r:
                    L.append(f"| {v} | {k} | {r['n']} | {r['crps']:.3f} | {r.get('crps_station_clim', float('nan')):.3f} | "
                             f"{r.get('crpss_vs_station_clim', float('nan')):+.3f} | {r['mae']:.2f} | {r['bias']:+.2f} | "
                             f"{r['coverage80']:.2f} | {r['coverage90']:.2f} |")
        L += ["", "Calibration effect (calibrated minus raw CRPS, daily means, block bootstrap 95% CI, DM p):", ""]
        for v, d in sv["variables"].items():
            c = d["calibrated_minus_raw_crps"]
            L.append(f"- {v}: {c['mean']:+.3f} ({c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}), p = {c['dm_p']:.2g}, {c['n_days']} days")
        L += ["", "Hazards from the served distribution vs stations (BSS against the station climatology; reliability error):", "",
              "| Hazard | Set | base rate | mean forecast | BSS | reliability error | AUC |", "|---|---|---|---|---|---|---|"]
        for v, d in sv["variables"].items():
            for k in ("cv_raw", "cv_calibrated_loso", "holdout_2026_calibrated"):
                for ev, e in (d.get(k) or {}).get("events", {}).items():
                    auc = e.get("auc")
                    L.append(f"| {ev} | {k} | {e['base_rate']:.3f} | {e['mean_forecast']:.3f} | {e.get('bss_vs_station_clim', float('nan')):+.3f} | "
                             f"{e['reliability_error']:.4f} | {'nan' if auc is None or auc != auc else f'{auc:.2f}'} |")
        L += ["", "A missing NWP model (CRPS of the two-model EMOS fallbacks, uncalibrated, same rows):", ""]
        for v, d in sv["variables"].items():
            L.append(f"- {v}: " + ", ".join(f"{k} {x:.3f}" for k, x in d["fallback_crps"].items()))
        L += ["", "The app's field-work decisions as served (backend/decisions.py: go when the chance that rain spoils the job is "
                  "below its cost/loss ratio; two-day jobs assume the days independent), scored at the stations:", "",
              "| Job | Spoiling rain | Days | C/L | Set | n | Spoil rate | Share 'go' | 'Go' stayed fine | 'Wait' would be spoiled | "
              "'Avoid' (risk >= 0.5) spoiled | Relative value |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for k, lab in (("decisions", "CV"), ("decisions_2026", "2026")):
            for job, d in (sv["variables"]["precip"].get(k) or {}).items():
                f2 = lambda x: "–" if x is None or x != x else f"{x:.2f}"
                L.append(f"| {job} | {d['spoiling_rain_mm']} mm | {d['days_needed']} | {d['cost_loss']} | {lab} | {d['n']} | "
                         f"{f2(d['spoil_rate'])} | {f2(d['share_go'])} | {f2(d['go_ok'])} | {f2(d['wait_spoiled'])} | "
                         f"{f2(d['avoid_spoiled'])} | {f2(d['relative_value'])} |")
        ex = sv["variables"]["precip"].get("extremes")
        if ex:
            L += ["", f"Station days with >= 64.5 mm ({ex['n_days_64_5']}): observed mean {ex['obs_mean']:.1f} mm; forecast median "
                      f"{ex['median_mean']:.1f} mm, 90th percentile {ex['p90_mean']:.1f} mm; P(>=35.5 mm) mean {ex['p_35_mean']:.2f} "
                      f"(>= 0.3 on {ex['share_p35_ge_0_3']:.0%} of them), P(>=64.5 mm) mean {ex['p_64_mean']:.2f}."]
        L.append("")
    pr = tables["point_recalibration"]
    if pr.get("by_var"):
        L += ["## Ablation: linear point recalibration of raw EMOS (leave-one-station-out)", "",
              "| Variable | Held-out station | n | CRPS before | CRPS after | Coverage before | Coverage after | spread factor | DM p |",
              "|---|---|---|---|---|---|---|---|---|"]
        for v, d in pr["by_var"].items():
            for s, r in d["stations"].items():
                L.append(f"| {v} | {s} | {r['n']} | {r['crps_before']:.3f} | {r['crps_after']:.3f} | "
                         f"{r['coverage90_before']:.2f} | {r['coverage90_after']:.2f} | {r['params']['spread_factor']:.2f} | "
                         f"{r['after_vs_before']['dm_p']:.3f} |")
        L.append("")
    return "\n".join(L)


def self_check():
    """The 2x2 scores and the recalibration on synthetic data with known answers."""
    yes, ob = np.array([1, 1, 0, 0, 1, 0], bool), np.array([1, 0, 1, 0, 1, 0], bool)
    c = _cat(yes, ob)
    assert c["hit_rate"] == 2 / 3 and c["false_alarm_ratio"] == 1 / 3 and abs(c["peirce"] - (2 / 3 - 1 / 3)) < 1e-12
    rng = np.random.default_rng(1)
    y = rng.normal(30, 2, 4000)
    too_narrow = (y + rng.normal(0, 1.5, 4000))[:, None] + 0.4 * stats.norm.ppf(LV)[None, :]
    a, b, k = _recal_fit(too_narrow, y)
    assert k > 2, k  # spread 0.4 vs error 1.5: must widen
    fixed = _recal_apply(too_narrow, a, b, k, "tmax")
    assert ((y >= fixed[:, 0]) & (y <= fixed[:, -1])).mean() > 0.8
    dry = np.zeros((50, len(LV)))  # an all-dry forecast must stay 0 mm after rain recalibration
    assert (_recal_apply(dry, *_recal_fit(np.vstack([dry, too_narrow.clip(0)]), np.r_[np.zeros(50), y], rain=True),
                         "precip")[:, 0] == 0).all()
    h = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert abs(h["a"] - 0.03) < 1e-12 and abs(h["c"] - 0.06) < 1e-12 and abs(h["b"] - 0.06) < 1e-12  # monotone
    assert _expense(np.array([True, False]), np.array([True, True]), 0.2) == 0.6


def main():
    self_check()
    meta = json.load(open(MODELS_DIR / "meta.json", encoding="utf-8"))
    ours = {v: meta["deployed"][v] for v in VARS}
    df, q = load()
    ours = {v: (m if f"{v}__{m}" in q else "qrnn") for v, m in ours.items()}
    raw_ours = dict(ours)  # the linear point-recalibration ablation is run on the uncalibrated deployed method
    ours = {v: ("served" if f"{v}__served" in q else m) for v, m in ours.items()}
    tables = {"methods_compared": ours, "official_comparison": official_comparison(df, q, ours),
              "point_recalibration": point_recalibration(df, q, raw_ours),
              "block_sensitivity": block_sensitivity(df, q, ours), "decision_value": decision_value(df, q, ours),
              "station_rain_0830": station_rain(df, q)}
    # Holm correction over the paper's main tests (station CV, 2026 hold-out, official comparison)
    met = json.load(open(RESULTS / "metrics.json", encoding="utf-8"))
    fam = {}
    for key in ("vs_station", "chronological_2026_vs_station"):
        for name, by_v in met.get(key, {}).get("significance", {}).items():
            # the paper's claims: EMOS against the raw ensemble and climatology, and the neural models against EMOS
            if name.startswith("emos_vs_") or name.endswith("_vs_emos"):
                for v, r in by_v.items():
                    if v != "precip":  # station rain is tested on the gauge window (station_rain), not the calendar day
                        fam[f"{key}: {name} {v}"] = r.get("dm_p")
    for per, d in tables["station_rain_0830"].items():
        for m, r in d["emos_vs"].items():
            fam[f"station rain 08:30 ({per}): emos vs {m}"] = r["dm_p"]
    for t, d in tables["official_comparison"].get("truth", {}).items():
        for v, r in d.items():
            fam[f"official vs ours ({t}) {v}"] = r["ours_median_vs_official"]["dm_p"]
    if (RESULTS / "served.json").exists():
        for v, d in json.load(open(RESULTS / "served.json", encoding="utf-8"))["variables"].items():
            fam[f"served: station calibration vs raw EMOS {v}"] = d["calibrated_minus_raw_crps"]["dm_p"]
    tables["holm_adjusted_p"] = holm(fam)
    json.dump(_finite(tables), open(RESULTS / "paper_tables.json", "w", encoding="utf-8"), indent=1, allow_nan=False)
    (RESULTS / "paper_tables.md").write_text(_md(_finite(tables)), encoding="utf-8")
    print((RESULTS / "paper_tables.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
