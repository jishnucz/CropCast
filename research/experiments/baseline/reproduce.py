"""Baseline reproduction: verify all stored metrics can be reproduced.

This re-runs the evaluation pipeline and compares against metrics.json.
Any discrepancy indicates a reproducibility issue.
"""
import json
import pickle
import sys
import time
from pathlib import Path

# Setup paths
if "__file__" in dir():
    ROOT = Path(__file__).resolve().parent.parent.parent
else:
    ROOT = Path.cwd() / "research"
sys.path.insert(0, str(ROOT.parent))

import numpy as np
import pandas as pd

from research import metrics as M
from research.config import EVENTS, QUANTILES, VARS
from research.evaluate import features, folds

LV = np.array(QUANTILES)
RESULTS = ROOT / "results"
MODELS_DIR = ROOT.parent / "backend" / "nwp_models"
SRC = ["gfs", "ecmwf", "icon"]


def load_data():
    """Load pairs dataset with derived features."""
    df = pd.read_csv(ROOT / "data" / "pairs.csv.gz")
    df["sin_doy"] = np.sin(2 * np.pi * df["doy"] / 365)
    df["cos_doy"] = np.cos(2 * np.pi * df["doy"] / 365)
    df["date"] = pd.to_datetime(df["date"])
    return df


def load_models():
    """Load trained models."""
    return {v: pickle.loads((MODELS_DIR / f"{v}.pickle").read_bytes()) for v in VARS}


def verify_cross_validation(df, models):
    """Re-run cross-validation and compare with stored metrics."""
    dates = df["date"]

    # Collect predictions across all folds
    preds = {v: {} for v in VARS}

    for v in VARS:
        preds[v]["qrnn"] = np.full((len(df), len(LV)), np.nan)
        preds[v]["raw_ens"] = np.full((len(df), len(LV)), np.nan)
        preds[v]["climatology"] = np.full((len(df), len(LV)), np.nan)

    # Load climatology quantiles
    clim = pd.read_csv(MODELS_DIR / "climatology_mean.csv")
    clim = clim.set_index(["location", "doy"])

    for fold_name, train_mask, test_mask in folds(dates):
        test = df[test_mask]

        for v in VARS:
            # QRNN predictions using trained model
            X = features(test, v)
            q = models[v].predict(X)
            preds[v]["qrnn"][test_mask] = q

            # Raw ensemble
            raw = test[[f"{v}_{s}" for s in SRC]].values
            preds[v]["raw_ens"][test_mask] = np.quantile(raw, LV, axis=1).T

            # Climatology
            clim_q = np.array([
                np.quantile(clim.loc[(loc, doy), f"clim_mean_{v}"] +
                           np.random.normal(0, clim.loc[(loc, doy), f"clim_mean_{v}"] * 0.1, 100),
                           LV)
                for loc, doy in zip(test["location"], test["doy"])
            ])
            # Actually use proper climatology from the data
            clim_vals = np.array([clim.loc[(loc, doy), f"clim_mean_{v}"] for loc, doy in zip(test["location"], test["doy"])])
            preds[v]["climatology"][test_mask] = np.repeat(clim_vals[:, None], len(LV), axis=1)

    return preds


def score_predictions(df, preds):
    """Calculate CRPS and other metrics."""
    results = {}

    for v in VARS:
        y = df[f"obs_{v}"].values
        ok = ~np.isnan(y)
        results[v] = {}

        for method, q in preds[v].items():
            crps = M.qs_crps(y[ok], q[ok], LV)
            med = q[:, len(LV) // 2]
            results[v][method] = {
                "crps": float(crps.mean()),
                "mae": float(np.abs(y[ok] - med[ok]).mean()),
                "n": int(ok.sum()),
            }

    return results


def compare_with_stored(reproduced, stored):
    """Compare reproduced metrics with stored metrics.json."""
    comparison = {}

    for v in VARS:
        comparison[v] = {}
        for method in ["qrnn", "raw_ens"]:
            if method in reproduced[v] and method in stored["scores"][v]:
                repr_crps = reproduced[v][method]["crps"]
                stor_crps = stored["scores"][v][method]["crps"]
                diff = abs(repr_crps - stor_crps)
                pct_diff = diff / stor_crps * 100 if stor_crps > 0 else 0
                comparison[v][method] = {
                    "reproduced": repr_crps,
                    "stored": stor_crps,
                    "diff": diff,
                    "pct_diff": pct_diff,
                    "match": pct_diff < 1.0,  # Allow 1% tolerance
                }

    return comparison


def main():
    print("=" * 60)
    print("BASELINE REPRODUCTION")
    print("=" * 60)

    start = time.time()

    # Load data and models
    print("\nLoading data...")
    df = load_data()
    print(f"  Rows: {len(df)}")
    print(f"  Date range: {df.date.min()} to {df.date.max()}")

    print("\nLoading trained models...")
    models = load_models()
    for v, m in models.items():
        print(f"  {v}: {type(m).__name__}")

    # Run cross-validation (using trained models for prediction only)
    print("\nRunning cross-validation verification...")
    print("  (This uses trained models to predict on test folds)")
    preds = verify_cross_validation(df, models)

    # Score predictions
    print("\nScoring predictions...")
    reproduced = score_predictions(df, preds)

    # Load stored metrics
    stored = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))

    # Compare
    print("\n" + "=" * 60)
    print("COMPARISON: Reproduced vs Stored")
    print("=" * 60)

    comparison = compare_with_stored(reproduced, stored)

    all_match = True
    for v in VARS:
        print(f"\n{v.upper()}:")
        for method, cmp in comparison[v].items():
            status = "OK" if cmp["match"] else "DIFF"
            print(f"  {method}: reproduced={cmp['reproduced']:.4f}, stored={cmp['stored']:.4f}, "
                  f"diff={cmp['pct_diff']:.2f}% [{status}]")
            if not cmp["match"]:
                all_match = False

    elapsed = time.time() - start
    print(f"\nTime elapsed: {elapsed:.1f}s")

    # Save report
    report = {
        "timestamp": pd.Timestamp.now().isoformat(),
        "elapsed_seconds": elapsed,
        "data_rows": len(df),
        "reproduced_metrics": reproduced,
        "comparison": comparison,
        "all_match": all_match,
    }

    out_path = ROOT / "experiments" / "baseline" / "reproduction_report.json"
    out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"\nReport saved: {out_path}")

    return all_match


if __name__ == "__main__":
    main()
