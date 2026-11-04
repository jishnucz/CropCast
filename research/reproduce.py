"""Reproduce the paper's tables from a frozen copy (research.freeze) and check every number against it.

  python -m research.reproduce [paper_v1]

Checks the frozen folders' hashes, fills a temporary workspace with the frozen results, out-of-fold forecasts and the
model's meta, runs research.paper_tables there on the frozen data (CROPCAST_DATASET=<name>, research/config.py) and
compares its paper_tables.json with the frozen one. Exit code 1 on any difference. The training scripts
(research.evaluate, served, rain_truth, experiments, tune) also run on the frozen data when CROPCAST_DATASET is set;
they write to research/results/reproduced/<name>/, never to the live results or models.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .config import HOLDOUT, REPO, ROOT
from .freeze import sha256, verify

# the registry version in production when the dataset was frozen (its manifest pins the file hashes)
MODELS = {"paper_v1": "served-2026-10-28-070c0da6"}
MODEL_FILES = ("meta.json", "locations.csv", "climatology_mean.csv")


def diff(a, b, path="", tol=1e-9):
    """Where two JSON trees differ; numbers are equal within tol (relative or absolute)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = [f"{path}/{k}: only in one" for k in sorted(a.keys() ^ b.keys())]
        return out + [d for k in sorted(a.keys() & b.keys()) for d in diff(a[k], b[k], f"{path}/{k}", tol)]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, f"{path}[{i}]", tol)]
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if num(a) and num(b):
        return [] if math.isclose(a, b, rel_tol=tol, abs_tol=tol) else [f"{path}: {a} != {b}"]
    return [] if (type(a), a) == (type(b), b) else [f"{path}: {a!r} != {b!r}"]  # True is not 1


def seed(name, work):
    """Fill the empty folder `work` with the frozen inputs of research.paper_tables; returns the frozen results folder."""
    frozen, data, raw = ROOT / "results" / "frozen" / name, ROOT / "datasets" / name, ROOT / "data" / "raw" / name
    for d in (frozen, data, raw):
        if not (d / "manifest.json").exists():
            raise SystemExit(f"{d} is missing (the raw out-of-fold copy is gitignored; it is made by research.freeze data)")
        if bad := verify(d):
            raise SystemExit(f"{d}: changed since it was frozen: {bad}")
    defined = json.loads((data / "manifest.json").read_text(encoding="utf-8"))["definitions"]["holdout_2026"]
    if tuple(defined) != HOLDOUT:
        raise SystemExit(f"config.HOLDOUT {HOLDOUT} differs from the frozen definition {defined}")
    model = REPO / "backend" / "nwp_models" / "registry" / MODELS[name]
    pinned = json.loads((model / "manifest.json").read_text(encoding="utf-8"))["files"]
    (work / "raw").mkdir()
    (work / "models").mkdir()
    for f in frozen.glob("*.json"):
        if f.name not in ("manifest.json", "paper_tables.json"):  # the expected output is never an input
            shutil.copy2(f, work / f.name)
    for f in raw.glob("*.npz"):
        shutil.copy2(f, work / "raw" / f.name)
    for f in MODEL_FILES:
        if sha256(model / f) != pinned[f]:
            raise SystemExit(f"{model / f} differs from its registry manifest")
        shutil.copy2(model / f, work / "models" / f)
    return frozen


def _self_check():
    assert diff({"a": [1, 2.0], "b": None}, {"a": [1, 2.0 + 1e-12], "b": None}) == []
    assert diff({"a": 1}, {"a": 2}) and diff({"a": 1}, {"b": 1}) and diff([1], [1, 2]) and diff(True, 1)


def main(argv=None):
    _self_check()
    args = sys.argv[1:] if argv is None else argv
    name = args[0] if args else "paper_v1"
    with tempfile.TemporaryDirectory(prefix="cropcast_reproduce_") as t:
        frozen = seed(name, Path(t))
        subprocess.run([sys.executable, "-B", "-m", "research.paper_tables"], cwd=REPO, check=True,
                       env=dict(os.environ, CROPCAST_DATASET=name, CROPCAST_RESULTS=t), stdout=subprocess.DEVNULL)
        got = json.loads((Path(t) / "paper_tables.json").read_text(encoding="utf-8"))
    bad = diff(got, json.loads((frozen / "paper_tables.json").read_text(encoding="utf-8")))
    if bad:
        print(f"{name}: {len(bad)} numbers differ from the frozen paper_tables.json, e.g.\n  " + "\n  ".join(bad[:20]))
        return 1
    print(f"{name}: paper_tables.json reproduced from the frozen data, every number within 1e-9")
    return 0


if __name__ == "__main__":
    sys.exit(main())
