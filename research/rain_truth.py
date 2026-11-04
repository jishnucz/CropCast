"""Which rainfall 'truth' should the post-processors learn from: ERA5 reanalysis or IMD gauge-gridded rain?

At the Palakkad gauge (IMD synoptic station 43335), ERA5 daily rain correlates r=0.38 with the measured rain, while IMD
0.25 deg gridded rain correlates r=0.79 and even the raw day-1 NWP forecasts reach r=0.53-0.55. A post-processor
trained on ERA5 therefore learns ERA5's rain, not the rain that falls. This experiment trains the same methods on each
target with the same blocked cross-validation (rows where IMD exists: 2024-03 .. 2025-12) and scores the out-of-fold
forecasts against: the station gauge (closest to independent; note IMD's gridding uses IMD gauges, likely including
this one), IMD gridded rain, and ERA5.

Usage: python -m research.rain_truth      Writes research/results/rain_truth.json
"""
import json
import time

import numpy as np
import pandas as pd

from .config import DATA_DIR, EVENTS, HOLDOUT, OOF_DIR, PAIRS, RESULTS
from .evaluate import LV, SRC, _finite, configure, event_scores, folds, make, significance, summarize, window0830

METHODS = ["mos", "emos", "lgbm", "qrnn", "transformer"]
RAIN_EVENTS = {k: e for k, e in EVENTS.items() if e[0] == "precip"}


def main():
    configure()
    t0 = time.time()
    full = pd.read_csv(PAIRS, parse_dates=["date"])
    full["sin_doy"], full["cos_doy"] = np.sin(2 * np.pi * full.doy / 365), np.cos(2 * np.pi * full.doy / 365)
    clim = pd.read_csv(DATA_DIR / "climatology.csv.gz")
    cq = lambda d: d[["location", "doy"]].merge(clim, on=["location", "doy"], how="left")[
        [f"clim_q{q:.2f}_precip" for q in LV]].values
    # common sample: IMD rain and NWP rain on both windows, so every arm is scored on the same rows
    df = full[full.imd_precip.notna()].reset_index(drop=True)
    w8 = window0830(df)
    has8 = df.index.isin(w8.index)
    df = df[has8].reset_index(drop=True)
    w8 = window0830(df)
    clim_q = cq(df)
    # arms: ERA5 target on calendar-day NWP rain (as in metrics.json); IMD target on calendar-day NWP rain; IMD target
    # on NWP rain summed over the gauge's own 08:30-08:30 window (the deployed configuration)
    target = {"era5": df, "imd": df.assign(obs_precip=df.imd_precip), "imd0830": w8.assign(obs_precip=w8.imd_precip)}

    preds = {"raw_ens": np.quantile(df[[f"precip_{s}" for s in SRC]].values, LV, axis=1).T,
             "raw_ens0830": np.quantile(w8[[f"precip_{s}" for s in SRC]].values, LV, axis=1).T, "climatology": clim_q}
    for name in (f"{m}_{t}" for m in METHODS for t in target):
        preds[name] = np.full((len(df), len(LV)), np.nan)
    for fold, tr, te in folds(df.date):
        for t, d in target.items():
            for m in METHODS:
                preds[f"{m}_{t}"][te] = make(m, "precip").fit(d[tr]).predict(d[te])
        print(f"fold {fold} done ({time.time() - t0:.0f}s)", flush=True)

    out = {"note": __doc__.split("Usage")[0].strip(), "rows": len(df),
           "period": [str(df.date.min().date()), str(df.date.max().date())], "verified_against": {}}
    refs = {"station": ("stn_{v}", df.stn_precip.notna().values), "imd": ("imd_{v}", np.ones(len(df), bool)),
            "era5": ("obs_{v}", np.ones(len(df), bool))}
    for ref, (col, mask) in refs.items():
        if mask.sum() < 30:  # too few cases to score (e.g. no station day inside the IMD period)
            continue
        sub = df[mask].reset_index(drop=True)
        sp = {"precip": {k: q[mask] for k, q in preds.items()}}
        out["verified_against"][ref] = {
            "n": int(mask.sum()),
            "scores": summarize(sub, sp, col, variables=["precip"])["precip"],
            "events": event_scores(sub, sp, {"precip": clim_q[mask]}, obs_col=col, events=RAIN_EVENTS),
            "imd_trained_vs_era5_trained": {m: significance(sub, sp, f"{m}_imd", f"{m}_era5", col, ["precip"])["precip"]
                                            for m in METHODS},
            "window0830_vs_calendar": {m: significance(sub, sp, f"{m}_imd0830", f"{m}_imd", col, ["precip"])["precip"]
                                       for m in METHODS},
        }
        if ref == "station":
            out["verified_against"][ref]["by_station"] = {
                loc: {k: summarize(sub[k_].reset_index(drop=True), {"precip": {n: q[mask][k_] for n, q in preds.items()}},
                                   col, variables=["precip"])["precip"][k]["crps"]
                      for k in ("climatology", "raw_ens", "raw_ens0830", *[f"{m}_imd0830" for m in METHODS])}
                for loc in sorted(sub.location.unique()) for k_ in [(sub.location == loc).values]}

    # clean forward test: train on IMD 2024-2025 (08:30 window), forecast 2026, score against the stations (Ogimet)
    w_all = window0830(full)
    tr = w_all[w_all.imd_precip.notna() & (w_all.date < HOLDOUT[0])].assign(obs_precip=lambda d: d.imd_precip)
    te = w_all[(w_all.date >= HOLDOUT[0]) & (w_all.date <= HOLDOUT[1]) & w_all.stn_precip.notna()].reset_index(drop=True)
    chrono = {}
    if len(te) >= 30:
        chrono = {"raw_ens0830": np.quantile(te[[f"precip_{s}" for s in SRC]].values, LV, axis=1).T, "climatology": cq(te)}
        for m in METHODS:
            chrono[f"{m}_imd0830"] = make(m, "precip").fit(tr).predict(te)
        sp = {"precip": chrono}
        out["chronological_2026_vs_station"] = {
            "n": int(len(te)), "period": [str(te.date.min().date()), str(te.date.max().date())],
            "locations": sorted(te.location.unique().tolist()),
            "scores": summarize(te, sp, "stn_{v}", variables=["precip"])["precip"],
            "events": event_scores(te, sp, {"precip": chrono["climatology"]}, obs_col="stn_{v}", events=RAIN_EVENTS),
            "vs_raw": {m: significance(te, sp, f"{m}_imd0830", "raw_ens0830", "stn_{v}", ["precip"])["precip"] for m in METHODS}}

    # out-of-sample 08:30-window rain forecasts at the station sites, for research.paper_tables
    from .config import STATIONS
    at = df.location.isin(list(STATIONS)).values
    ta = te.location.isin(list(STATIONS)).values if len(chrono) else np.zeros(0, bool)
    cat = lambda a, b: np.concatenate([a, b]) if len(chrono) else a
    np.savez_compressed(
        OOF_DIR / "oof_rain0830_stations.npz",
        date=cat(df.date[at].dt.strftime("%Y-%m-%d").to_numpy("U10"), te.date[ta].dt.strftime("%Y-%m-%d").to_numpy("U10") if len(chrono) else None),
        location=cat(df.location[at].to_numpy("U40"), te.location[ta].to_numpy("U40") if len(chrono) else None),
        lead=cat(df.lead.values[at], te.lead.values[ta] if len(chrono) else None),
        raw_mean=cat(w8[[f"precip_{s}" for s in SRC]].mean(axis=1).values[at],
                     te[[f"precip_{s}" for s in SRC]].mean(axis=1).values[ta] if len(chrono) else None),
        **{f"precip__{m}": cat(preds[f"{m}_imd0830"][at], chrono[f"{m}_imd0830"][ta] if len(chrono) else None).astype(np.float32)
           for m in METHODS})
    out["runtime_s"] = round(time.time() - t0)
    json.dump(_finite(out), open(RESULTS / "rain_truth.json", "w", encoding="utf-8"), indent=1, allow_nan=False)

    print(f"\nrows {len(df)}, {out['period'][0]} .. {out['period'][1]}")
    for ref, r in out["verified_against"].items():
        print(f"\n== verified against {ref} (n={r['n']}) ==   CRPS (lower better) | CRPSS vs clim")
        for name in ["raw_ens", "raw_ens0830", *[f"{m}_{t}" for m in METHODS for t in target]]:
            s_ = r["scores"][name]
            print(f"  {name:18} {s_['crps']:7.3f} | {s_['crpss_vs_clim']:+.3f}")
    if "chronological_2026_vs_station" in out:
        c = out["chronological_2026_vs_station"]
        print(f"\n== 2026 hold-out vs stations (n={c['n']}) ==")
        for name, s_ in c["scores"].items():
            print(f"  {name:18} {s_['crps']:7.3f} | {s_['crpss_vs_clim']:+.3f}")


if __name__ == "__main__":
    main()
