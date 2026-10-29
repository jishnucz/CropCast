"""Paper figures, drawn only from research/results/metrics.json.

Usage: python -m research.figures
"""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .config import FIGURES, RESULTS, locations  # noqa: E402

STYLE = {"climatology": ("#9ca3af", "Climatology"), "raw_gfs": ("#f59e0b", "GFS"), "raw_ecmwf": ("#3b82f6", "ECMWF"),
         "raw_icon": ("#a855f7", "ICON"), "raw_mean": ("#64748b", "Raw mean"), "raw_ens": ("#0ea5e9", "Raw ensemble"),
         "mos": ("#ef4444", "Linear MOS"), "lgbm": ("#16a34a", "LightGBM-Q"), "qrnn": ("#d946ef", "QRNN"),
         "transformer": ("#0f766e", "Transformer")}
SHOWN = ["climatology", "raw_ens", "raw_ecmwf", "mos", "lgbm", "qrnn", "transformer"]
UNITS = {"tmax": "Tmax CRPS (°C)", "tmin": "Tmin CRPS (°C)", "precip": "Rain CRPS (mm)"}


def main():
    r = json.load(open(RESULTS / "metrics.json", encoding="utf-8"))
    FIGURES.mkdir(exist_ok=True)

    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8))
    for ax, (v, methods) in zip(axes, r["scores"].items()):
        for m, s in ((m, methods[m]) for m in SHOWN if m in methods):
            leads = sorted(s["by_lead"], key=int)
            ax.plot([int(x) for x in leads], [s["by_lead"][x]["crps"] for x in leads], marker="o", ms=3,
                    color=STYLE[m][0], label=STYLE[m][1], lw=2.4 if m == r["best_method"][v] else 1.2)
        ax.set_xlabel("Lead time (days)")
        ax.set_ylabel(UNITS[v])
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig_crps_by_lead.png", dpi=200)

    evs = ["rain_35", "heat_35", "dry_day"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for ax, ev in zip(axes, evs):
        ax.plot([0, 1], [0, 1], "k--", lw=0.8)
        for m in ("raw_ens", "mos", "lgbm", "qrnn", "transformer"):
            rel = [b for b in r["events"][ev]["methods"][m]["reliability"] if b["n"] >= 20]
            ax.plot([b["p_mean"] for b in rel], [b["o_freq"] for b in rel], marker="o", color=STYLE[m][0], label=STYLE[m][1])
        ax.set_title(f"{ev} (base rate {r['events'][ev]['base_rate']:.1%})", fontsize=10)
        ax.set_xlabel("Forecast probability")
        ax.set_ylabel("Observed frequency")
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig_reliability.png", dpi=200)

    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8))
    for ax, ev in zip(axes, evs):
        for m in ("raw_ens", "mos", "lgbm", "qrnn", "transformer"):
            rev = r["events"][ev]["methods"][m]["rev"]
            ax.plot([float(a) for a in rev], [max(x, -0.2) for x in rev.values()], marker="o", color=STYLE[m][0], label=STYLE[m][1])
        ax.axhline(0, color="k", lw=0.8)
        ax.set_title(ev, fontsize=10)
        ax.set_xlabel("Cost / loss ratio")
        ax.set_ylabel("Relative economic value")
        ax.set_ylim(-0.2, 1)
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig_economic_value.png", dpi=200)

    if "vs_imd" in r:
        sc = r["vs_imd"]["scores"]["precip"]
        ms = [m for m in SHOWN if m in sc]
        fig, ax = plt.subplots(figsize=(7, 3.6))
        era5 = [r["scores"]["precip"][m]["crpss_vs_clim"] for m in ms]
        imd = [sc[m]["crpss_vs_clim"] for m in ms]
        x = range(len(ms))
        ax.bar([i - 0.2 for i in x], era5, 0.4, label="vs ERA5 (all data)", color="#94a3b8")
        ax.bar([i + 0.2 for i in x], imd, 0.4, label="vs IMD gauges (2025)", color="#0ea5e9")
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xticks(list(x), [STYLE[m][1] for m in ms], rotation=20, fontsize=8)
        ax.set_ylabel("Rain CRPSS vs climatology")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        fig.savefig(FIGURES / "fig_rain_skill_era5_vs_imd.png", dpi=200)

    locs = locations()
    fig, ax = plt.subplots(figsize=(5, 5))
    for zone, g in locs.groupby("agro_zone"):
        ax.scatter(g.longitude, g.latitude, label=zone, s=40)
    for row in locs.itertuples():
        ax.annotate(row.location, (row.longitude, row.latitude), fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.set_xlabel("Longitude (°E)")
    ax.set_ylabel("Latitude (°N)")
    ax.legend(fontsize=6)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES / "fig_locations.png", dpi=200)

    exp_file = RESULTS / "experiments.json"
    if exp_file.exists():  # written by python -m research.experiments
        x = json.load(open(exp_file, encoding="utf-8"))
        hz = list(x["hazards"])
        ms = [("raw_ens", "Raw ensemble", "#7fa8cf"), ("qrnn_quantiles", "QRNN quantiles", "#9a4f8c"),
              ("logistic", "Logistic (direct)", "#b8461b"), ("lgbm_clf", "LightGBM classifier (direct)", "#15212c")]
        fig, ax = plt.subplots(figsize=(9, 3.8))
        w = 0.2
        for i, (m, label, c) in enumerate(ms):
            vals = [x["hazards"][h]["methods"][m]["bss_vs_clim"] or 0 for h in hz]
            ax.bar([j + (i - 1.5) * w for j in range(len(hz))], vals, w, label=label, color=c)
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xticks(range(len(hz)), [f"{h}\n(base {x['hazards'][h]['base_rate']:.1%})" for h in hz], fontsize=8)
        ax.set_ylabel("Brier skill vs climatology")
        ax.legend(fontsize=7, ncol=2)
        ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        fig.savefig(FIGURES / "fig_hazard_models.png", dpi=200)
    print("figures written to", FIGURES)


if __name__ == "__main__":
    main()
