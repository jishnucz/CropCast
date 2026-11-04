"""Freeze copies of the files behind the paper, with SHA-256 hashes, so later runs cannot change them unnoticed.

Usage:
  python -m research.freeze results <name>   research/results/*.json, *.md -> research/results/frozen/<name>/
  python -m research.freeze data <name>      paper data -> research/datasets/<name>/, raw out-of-fold forecasts ->
                                             research/data/raw/<name>/ (gitignored); definitions in manifest.json
  python -m research.freeze files <name> <file>...   the named result files -> research/results/frozen/<name>/
  python -m research.freeze verify <dir>     re-hash a frozen folder against its manifest
A frozen folder is never overwritten (docs/audit/O_continuous_learning.md section 1).
"""
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys

import pandas as pd

from .config import PROCESSED, RAW, REPO, RESULTS

DATA_FILES = ["pairs.csv.gz", "climatology.csv.gz", "kau_bulletin_forecasts.csv"]
RAW_FILES = ["oof_stations.npz", "oof_rain0830_stations.npz", "oof_served_stations.npz"]
DEFINITIONS = {  # the evaluation design the paper reports (research/evaluate.py, served.py, rain_truth.py)
    "cv": "blocked by two-month periods, 7-day buffer (research/evaluate.py folds)",
    "holdout_2026": ["2026-01-01", "2026-10-28"],
    "rolling_origin": "quarterly from 2025-01-01, expanding window, 7-day gap",
    "rain_truth_cv_period": ["2024-03-01", "2025-12-30"],
    "rain_window": "08:30-08:30 IST (RAIN_0830) for every rain score against gauges",
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _git():
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout.strip())
        return {"commit": head, "working_tree_dirty": dirty}
    except OSError:
        return {"commit": None, "working_tree_dirty": None}


def _copy(files, dest):
    if dest.exists():
        raise SystemExit(f"{dest} already exists; a frozen folder is never overwritten")
    dest.mkdir(parents=True)
    out = []
    for f in files:
        shutil.copy2(f, dest / f.name)
        out.append({"file": f.name, "sha256": sha256(dest / f.name), "bytes": (dest / f.name).stat().st_size,
                    "source": str(f.relative_to(REPO)).replace("\\", "/")})
    return out


def _write_manifest(dest, entries, extra):
    m = {"created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "git": _git(),
         "files": entries} | extra
    (dest / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def freeze_results(name):
    files = sorted(p for p in RESULTS.iterdir() if p.is_file() and p.suffix in (".json", ".md"))
    dest = RESULTS / "frozen" / name
    return _write_manifest(dest, _copy(files, dest), {"kind": "results"})


def freeze_files(name, paths):
    from pathlib import Path
    dest = RESULTS / "frozen" / name
    return _write_manifest(dest, _copy([Path(p).resolve() for p in paths], dest), {"kind": "results"})


def freeze_data(name):
    dest = PROCESSED.parent / "datasets" / name
    entries = _copy([PROCESSED / f for f in DATA_FILES], dest)
    raw_dest = RAW / name
    raw_entries = _copy([RAW / f for f in RAW_FILES if (RAW / f).exists()], raw_dest)
    p = pd.read_csv(dest / "pairs.csv.gz", usecols=["location", "date"], parse_dates=["date"])
    summary = {"rows": int(len(p)), "locations": int(p.location.nunique()), "dates": int(p.date.nunique()),
               "first": str(p.date.min().date()), "last": str(p.date.max().date())}
    _write_manifest(raw_dest, raw_entries, {"kind": "raw out-of-fold forecasts (gitignored copy)"})
    return _write_manifest(dest, entries, {"kind": "data", "pairs": summary, "definitions": DEFINITIONS,
                                           "raw_copy": str(raw_dest.relative_to(REPO)).replace("\\", "/"),
                                           "raw_files": raw_entries})


def verify(folder):
    from pathlib import Path
    folder = Path(folder)
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    bad = [e["file"] for e in m["files"] if sha256(folder / e["file"]) != e["sha256"]]
    return bad


def _self_check():
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "a.txt"
        f.write_text("x", encoding="utf-8")
        assert sha256(f) == "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881"
        try:
            _copy([f], Path(t))  # existing folder must be refused
            raise AssertionError("overwrote a frozen folder")
        except SystemExit:
            pass


if __name__ == "__main__":
    _self_check()
    kind, arg = sys.argv[1], sys.argv[2]
    if kind == "results":
        print(json.dumps(freeze_results(arg)["git"]), "frozen results:", arg)
    elif kind == "data":
        print(json.dumps(freeze_data(arg)["pairs"]), "frozen data:", arg)
    elif kind == "files":
        print(json.dumps(freeze_files(arg, sys.argv[3:])["git"]), "frozen files:", arg)
    elif kind == "verify":
        bad = verify(arg)
        print("ok" if not bad else f"CHANGED: {bad}")
        sys.exit(1 if bad else 0)
    else:
        raise SystemExit(__doc__)
