"""Figures for the manuscript, drawn only from the result files (metrics.json, served.json, paper_tables.json).

Usage: python -m research.paper_figures   -> research/figures/paper_fig*.png
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import pandas as pd

from .config import FIGURES, MODELS_DIR, RESULTS, STATIONS

C = {"ours": "#1f6f8b", "raw": "#c08a1e", "imd": "#b8461b", "clim": "#8a8f96", "alt": "#6f9a5a"}
VNAME = {"tmax": "Tmax (°C)", "tmin": "Tmin (°C)", "precip": "Rain (mm)"}
MNAME = {"climatology": "ERA5 climatology", "raw_ens": "Raw ensemble", "mos": "MOS", "emos": "EMOS", "lgbm": "LightGBM",
         "qrnn": "QRNN", "transformer": "Transformer"}
OPNAME = {"spraying": "Spraying", "sun_drying": "Sun-drying", "drying": "Sun-drying", "fertiliser_topdress": "Top-dressing",
          "topdress": "Top-dressing"}


def _save(fig, name):
    fig.tight_layout()
    fig.savefig(FIGURES / name, dpi=200)
    plt.close(fig)


def fig_area():
    loc = pd.read_csv(MODELS_DIR / "locations.csv")  # the 14 locations that have forecast-observation pairs
    fig, ax = plt.subplots(figsize=(6, 5))
    st = loc.location.isin(list(STATIONS))
    ax.scatter(loc.longitude[~st], loc.latitude[~st], s=40, color=C["ours"], label="Forecast locations (Palakkad blocks)")
    ax.scatter(loc.longitude[st], loc.latitude[st], s=90, marker="^", color=C["imd"], label="IMD synoptic stations (truth)")
    for r in loc.itertuples():
        ax.annotate(r.location, (r.longitude, r.latitude), fontsize=7, xytext=(4, 3), textcoords="offset points")
    ax.set(xlabel="Longitude (°E)", ylabel="Latitude (°N)", title="Study area: Palakkad district, Kerala, India")
    ax.margins(x=0.08, y=0.08)  # room for the labels at the edges
    ax.legend(fontsize=7, loc="lower right")  # the top left holds Attappadi
    ax.grid(alpha=0.3)
    _save(fig, "paper_fig1_area.png")


def fig_methods(met, sv, pt):
    # temperature: metrics.json (blocked CV); rain: the gauge window 08:30-08:30 IST, IMD-trained (paper_tables.json),
    # never the calendar-day rain, whose window differs from the gauge's (audit Q, risk 7). 19-quantile CRPS throughout.
    s = met["vs_station"]["scores"] | {"precip": pt["station_rain_0830"]["cv"]["scores"]}
    meths = ["climatology", "raw_ens", "mos", "emos", "lgbm", "qrnn", "transformer"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    for ax, v in zip(axes, ("tmax", "tmin", "precip")):
        vals = [s[v][m]["crps"] for m in meths]
        labels = [MNAME[m] for m in meths]
        cols = [C["clim"], C["raw"]] + [C["ours"] if m == "emos" else C["alt"] for m in meths[2:]]
        ax.bar(range(len(vals)), vals, color=cols)
        ax.set_xticks(range(len(vals)), labels, rotation=45, ha="right", fontsize=8)
        ax.set(title=VNAME[v] + (" (08:30-08:30 IST)" if v == "precip" else ""), ylabel="CRPS at IMD stations (lower is better)")
    _save(fig, "paper_fig2_methods.png")


def fig_reliability(sv):
    evs = [("precip", "dry_day", "Dry day (< 1 mm)", "cv_raw"), ("precip", "rain_35", "Rain ≥ 35.5 mm", "cv_raw"),
           ("tmax", "heat_35", "Tmax ≥ 35 °C", "cv_calibrated_loso")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    for ax, (v, ev, title, served) in zip(axes, evs):
        ax.plot([0, 1], [0, 1], color="#999", lw=1, ls="--")
        sets = [("cv_raw", "EMOS (uncalibrated)", C["raw"])] + ([("cv_calibrated_loso", "EMOS + station PIT map (LOSO)", C["ours"])] if v != "precip" else [])
        for k, lab, col in sets:
            rel = [b for b in sv["variables"][v][k]["events"][ev]["reliability"] if b["n"] >= 30]
            ax.plot([b["p_mean"] for b in rel], [b["o_freq"] for b in rel], "o-", color=col, label=lab, ms=4)
        ax.set(xlim=(0, 1), ylim=(0, 1), title=f"{title} (served: {'calibrated' if served != 'cv_raw' else 'EMOS'})",
               xlabel="Forecast probability", ylabel="Observed frequency")
        ax.legend(fontsize=7, loc="upper left")
    _save(fig, "paper_fig3_reliability.png")


def fig_official(pt):
    oc = pt["official_comparison"]["truth"]["station"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    vs = [v for v in ("tmax", "tmin", "precip") if v in oc]
    x = np.arange(len(vs))
    for i, (k, lab, col) in enumerate((("imd_official", "IMD district forecast", C["imd"]), ("raw_mean", "Raw 3-model mean", C["raw"]),
                                       ("ours_median", "Served forecast (median)", C["ours"]))):
        axes[0].bar(x + (i - 1) * 0.27, [oc[v]["mae"][k] for v in vs], 0.27, color=col, label=lab)
    axes[0].set_xticks(x, [VNAME[v] for v in vs])
    axes[0].set(ylabel="Mean absolute error at stations", title="Against the official forecast (same cases)")
    axes[0].legend(fontsize=7)
    ev = oc["precip"]["events"]
    names = list(ev)
    xx = np.arange(len(names))
    axes[1].bar(xx - 0.2, [ev[n]["imd_official"]["peirce"] for n in names], 0.4, color=C["imd"], label="IMD district forecast")
    axes[1].bar(xx + 0.2, [ev[n]["ours_p>=0.5"]["peirce"] for n in names], 0.4, color=C["ours"], label="Served forecast, P ≥ 0.5")
    axes[1].set_xticks(xx, ["≥ 2.5 mm", "≥ 35.5 mm", "≥ 64.5 mm"])
    axes[1].set(ylabel="Peirce skill score", title="Rain events (pre-set threshold)")
    axes[1].legend(fontsize=7)
    _save(fig, "paper_fig4_official.png")


def fig_value(pt):
    dv = pt["decision_value"]["operations"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
    for ax, (op, r) in zip(axes, dv.items()):
        a = sorted(float(k) for k in r["value"])
        for k, lab, col in (("ours", "Served forecast", C["ours"]), ("imd_official", "IMD district forecast", C["imd"]), ("raw_mean", "Raw model mean", C["raw"])):
            ax.plot(a, [r["value"][str(x)][k] if r["value"][str(x)][k] is not None else np.nan for x in a], "o-", color=col, label=lab)
        ax.axhline(0, color="k", lw=0.7)
        ax.set(title=f"{OPNAME.get(op, op.replace('_', ' ').capitalize())} (rain ≥ {r['threshold_mm']:g} mm)", xlabel="Cost / loss ratio", ylim=(-0.8, 1))
    axes[0].set_ylabel("Relative economic value")
    axes[0].legend(fontsize=7)
    _save(fig, "paper_fig5_value.png")


def fig_lead(sv):
    fig, ax = plt.subplots(figsize=(6, 3.6))
    for v, col in (("tmax", C["imd"]), ("tmin", C["ours"])):
        d = sv["variables"][v]["by_lead_calibrated"]
        L = sorted(int(k) for k in d)
        ax.plot(L, [d[str(k)]["crps"] for k in L], "o-", color=col, label=VNAME[v])
    ax.set(xlabel="Lead day", ylabel="CRPS at stations (served, calibrated)", title="Skill by lead time")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    _save(fig, "paper_fig6_lead.png")


def main():
    FIGURES.mkdir(exist_ok=True)
    met = json.load(open(RESULTS / "metrics.json", encoding="utf-8"))
    sv = json.load(open(RESULTS / "served.json", encoding="utf-8"))
    pt = json.load(open(RESULTS / "paper_tables.json", encoding="utf-8"))
    fig_area()
    fig_methods(met, sv, pt)
    fig_reliability(sv)
    fig_official(pt)
    fig_value(pt)
    fig_lead(sv)
    print("figures written to", FIGURES)


if __name__ == "__main__":
    main()
