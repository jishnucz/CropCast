"""Read-only statistical-power analysis for the audit (Q_current_state_audit.md risk 9, N_operational_dashboard.md).

How many days of daily operational verification are needed before a paired test can separate two models with the
effect sizes already seen in the cross-validated station results?

Inputs (all existing, nothing is refitted):
  research/data/raw/oof_stations.npz        out-of-fold quantile forecasts at the three stations (research.evaluate)
  research/data/raw/oof_rain0830_stations.npz  IMD-trained rain on the 08:30-08:30 window (research.rain_truth)
  research/data/raw/oof_served_stations.npz  the served forecast, out of sample (research.served)
  research/data/pairs.csv.gz                station observations (stn_tmax, stn_tmin, stn_precip)
Output: docs/audit/analysis/power_analysis.json (and a printed summary).

Method: per day, the mean CRPS difference d_t between two models over all station rows of that day (as in
research.evaluate.significance); long-run variance by Newey-West with lag 7 (as research.metrics.diebold_mariano);
days needed for a two-sided test at alpha with power 1-beta: n = ((z_{1-alpha/2} + z_{1-beta}) * sigma_LR / delta)^2.
This assumes the effect and the day-to-day variability stay as in 2024-2026.
Run from the repository root:  python -B docs/audit/analysis/power_analysis.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "research" / "data" / "raw"
OUT = Path(__file__).with_name("power_analysis.json")
LV = np.round(np.arange(1, 20) * 0.05, 2)
KEY = ["date", "location", "lead"]


def qs_crps(y, q):
    """Same formula as research.metrics.qs_crps (19 levels)."""
    y = y[:, None]
    pin = np.where(y >= q, LV[None, :] * (y - q), (1 - LV[None, :]) * (q - y))
    return 2 * pin.mean(axis=1)


def long_run_sd(d, lag=7):
    e = d - d.mean()
    n = len(d)
    v = e @ e / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(np.sqrt(max(v, 0.0)))


def acf(d, k):
    e = d - d.mean()
    return float((e[k:] @ e[:-k]) / (e @ e)) if len(d) > k else float("nan")


def days_needed(delta, sd_lr, alpha=0.05, power=0.8):
    if delta == 0 or not np.isfinite(delta):
        return None
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return int(np.ceil((z * sd_lr / abs(delta)) ** 2))


def mde(sd_lr, n, alpha=0.05, power=0.8):
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * sd_lr / np.sqrt(n))


def frame(npz, prefix=""):
    z = np.load(npz)
    if prefix:
        idx = pd.DataFrame({"date": pd.to_datetime(z[f"{prefix}__date"]), "location": z[f"{prefix}__location"],
                            "lead": z[f"{prefix}__lead"]})
    else:
        idx = pd.DataFrame({"date": pd.to_datetime(z["date"]), "location": z["location"], "lead": z["lead"]})
    return z, idx


pairs = pd.read_csv(REPO / "research" / "data" / "pairs.csv.gz", parse_dates=["date"],
                    usecols=KEY + ["stn_tmax", "stn_tmin", "stn_precip"])

forecasts = {}  # (variable, method) -> DataFrame with KEY + crps
z, idx = frame(RAW / "oof_stations.npz")
base = idx.merge(pairs, on=KEY, how="left")
for v in ("tmax", "tmin"):
    for m in ("emos", "mos", "lgbm", "qrnn", "transformer", "raw_ens", "climatology"):
        k = f"{v}__{m}"
        y = base[f"stn_{v}"].values
        ok = ~np.isnan(y) & ~np.isnan(z[k][:, 0])
        forecasts[(v, m)] = base.loc[ok, KEY].assign(crps=qs_crps(y[ok], z[k][ok].astype(float)))
z, idx = frame(RAW / "oof_rain0830_stations.npz")  # rain on the gauges' own 08:30-08:30 window
base = idx.merge(pairs, on=KEY, how="left")
for m in ("emos", "mos", "lgbm", "qrnn", "transformer"):
    y = base["stn_precip"].values
    k = f"precip__{m}"
    ok = ~np.isnan(y) & ~np.isnan(z[k][:, 0])
    forecasts[("precip", m)] = base.loc[ok, KEY].assign(crps=qs_crps(y[ok], z[k][ok].astype(float)))
z = np.load(RAW / "oof_served_stations.npz")
for v in ("tmax", "tmin", "precip"):
    idx = pd.DataFrame({"date": pd.to_datetime(z[f"{v}__date"]), "location": z[f"{v}__location"], "lead": z[f"{v}__lead"]})
    base = idx.merge(pairs, on=KEY, how="left")
    y = base[f"stn_{v}"].values
    ok = ~np.isnan(y) & ~np.isnan(z[f"{v}__served"][:, 0])
    forecasts[(v, "served")] = base.loc[ok, KEY].assign(crps=qs_crps(y[ok], z[f"{v}__served"][ok].astype(float)))


def compare(v, a, b, subset=None, label="all stations, leads 1-6"):
    fa, fb = forecasts[(v, a)], forecasts[(v, b)]
    j = fa.merge(fb, on=KEY, suffixes=("_a", "_b"))
    if subset is not None:
        j = j[subset(j)]
    daily = j.assign(d=j.crps_a - j.crps_b).groupby("date").d.mean().sort_index()
    d = daily.values
    if len(d) < 30:
        return None
    sd_lr = long_run_sd(d)
    delta = float(d.mean())
    stat = delta / (sd_lr / np.sqrt(len(d))) if sd_lr > 0 else 0.0
    return {"variable": v, "a": a, "b": b, "subset": label, "rows": int(len(j)), "days": int(len(d)),
            "mean_crps_a": float(j.crps_a.mean()), "mean_crps_b": float(j.crps_b.mean()),
            "delta_daily_mean": delta, "sd_daily": float(d.std(ddof=1)), "acf_lag1": acf(d, 1), "acf_lag7": acf(d, 7),
            "sd_long_run_nw7": sd_lr, "dm_stat": float(stat), "dm_p": float(2 * (1 - stats.norm.cdf(abs(stat)))),
            "days_needed_80pct_power_alpha05": days_needed(delta, sd_lr),
            "days_needed_80pct_power_alpha_holm15": days_needed(delta, sd_lr, alpha=0.05 / 15),
            "mde_at_days": {str(n): mde(sd_lr, n) for n in (30, 90, 180, 365, 730)}}


rows = []
for v in ("tmax", "tmin", "precip"):
    for b in ("mos", "lgbm", "qrnn", "transformer") + (("raw_ens", "climatology") if v != "precip" else ()):
        r = compare(v, "emos", b)
        if r:
            rows.append(r)
    for b in ("emos",):
        r = compare(v, "served", b)
        if r:
            rows.append(r)
# sparser operational views: lead 1 only; one station only (Palakkad), all leads
for v in ("tmax", "tmin", "precip"):
    for b in ("qrnn", "transformer"):
        for sub, lab in ((lambda j: j.lead == 1, "all stations, lead 1 only"),
                         (lambda j: j.location == "Palakkad", "Palakkad only, leads 1-6")):
            r = compare(v, "emos", b, sub, lab)
            if r:
                rows.append(r)

OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
print(f"{'var':6} {'a':7} {'b':12} {'subset':28} {'days':>5} {'delta':>8} {'sdLR':>7} {'acf1':>5} {'p':>7} "
      f"{'need':>7} {'needHolm':>8} {'MDE90':>7} {'MDE365':>7}")
for r in rows:
    print(f"{r['variable']:6} {r['a']:7} {r['b']:12} {r['subset']:28} {r['days']:5d} {r['delta_daily_mean']:8.4f} "
          f"{r['sd_long_run_nw7']:7.4f} {r['acf_lag1']:5.2f} {r['dm_p']:7.4f} {str(r['days_needed_80pct_power_alpha05']):>7} "
          f"{str(r['days_needed_80pct_power_alpha_holm15']):>8} {r['mde_at_days']['90']:7.4f} {r['mde_at_days']['365']:7.4f}")
