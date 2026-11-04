"""Shadow models (docs/audit/L_daily_ingestion_architecture.md 2.3): linear MOS, LightGBM, the quantile neural network
and the Transformer, trained exactly as in the research comparison (research.evaluate.make on fit_frame: rain on the
08:30 window and IMD gauge rain) on all pairs. They run on every 07:00 issue (backend/nwp_advisory.log_shadow) and are
archived and verified like the served forecast, but are never shown to farmers or promoted from here.

Usage: python -m research.shadow train    -> backend/nwp_models/shadow/<variable>_<method>.pickle and manifest.json
"""
import datetime as dt
import json
import pickle
import subprocess
import sys
import time

import numpy as np
import pandas as pd

from .config import MODELS_DIR, PROCESSED, REPO, VARS
from .freeze import sha256

SHADOW = MODELS_DIR / "shadow"
METHODS = ("mos", "lgbm", "qrnn", "transformer")


def train():
    from . import evaluate as E
    E.configure()
    df = pd.read_csv(PROCESSED / "pairs.csv.gz", parse_dates=["date"]).reset_index(drop=True)
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    SHADOW.mkdir(parents=True, exist_ok=True)
    files, t0 = {}, time.time()
    for v in VARS:
        frame = E.fit_frame(df, v)
        for m in METHODS:
            f = SHADOW / f"{v}_{m}.pickle"
            f.write_bytes(pickle.dumps(E.make(m, v).fit(frame)))
            files[f.name] = sha256(f)
            print(f"shadow {v} {m}: {len(frame)} rows ({time.time() - t0:.0f}s)", flush=True)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    (SHADOW / "manifest.json").write_text(json.dumps({
        "trained_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "trained_through": str(df.date.max().date()),
        "methods": METHODS, "files": files, "code_commit": commit,
        "note": "shadow only: archived and verified, never served"}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] != ["train"]:
        raise SystemExit(__doc__)
    train()
