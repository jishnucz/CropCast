"""Tests for the model registry and promotion gate (docs/audit/P_implementation_roadmap.md WP8). Temporary folders only.
Run: python -m research.test_registry
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

from . import registry as R
from .config import MODELS_DIR, REPO


def main():
    tmp = Path(tempfile.mkdtemp(prefix="cropcast_registry_"))
    models = tmp / "nwp_models"
    models.mkdir()
    for f in R.FILES:
        shutil.copy2(MODELS_DIR / f, models / f)
    R.MODELS_DIR, R.REG, R.PROD, R.LOG = models, models / "registry", models / "production.json", models / "registry" / "log.jsonl"

    first = R.register_current()
    assert R.production()["version"] == first and not R.verify(first)
    assert R.register(models, "again") == first  # the same content is the same version

    # a challenger: different model content gives a new version that starts as a candidate
    meta = json.loads((models / "meta.json").read_text(encoding="utf-8"))
    pack = tmp / "pack"
    pack.mkdir()
    for f in R.FILES:
        shutil.copy2(models / f, pack / f)
    (pack / "served.pickle").write_bytes((models / "served.pickle").read_bytes() + b"\0")  # stands in for a refit
    (pack / "meta.json").write_text(json.dumps(meta | {"trained_through": "2026-12-01"}), encoding="utf-8")
    cand = R.register(pack, "test candidate")
    assert cand != first and R.state(cand) == "candidate"

    # it cannot reach production without passing the gate ...
    for st in ("candidate", "rejected"):
        if st == "rejected":
            R._event("evaluated", cand, status="rejected")
        try:
            R.promote(cand)
            raise AssertionError(f"a {st} challenger reached production")
        except SystemExit:
            pass
    assert R.production()["version"] == first
    # ... writing model files into backend/nwp_models does not change what is served
    sys.path.insert(0, str(REPO / "backend"))
    import nwp_advisory as N
    N.MODELS_DIR, N.PRODUCTION = models, models / "production.json"
    (models / "served.pickle").write_bytes(b"a research run wrote this")
    src, _ = N._source()
    assert src == models / "registry" / first
    N._check_hashes(src)  # the served version is intact

    # an explicit, logged override promotes; rollback returns to the previous champion
    R.promote(cand, override="test: owner decision")
    assert R.production()["version"] == cand and R.production()["previous"] == first
    assert (models / "served.pickle").read_bytes() == (R.REG / cand / "served.pickle").read_bytes()  # legacy copy follows
    R.rollback("test rollback")
    assert R.production()["version"] == first
    kinds = [e["event"] for e in R.events()]
    assert kinds.count("promoted") == 3 and "evaluated" in kinds  # first champion, override, rollback

    # a tampered version is never served and never promoted
    (R.REG / cand / "served.pickle").write_bytes(b"tampered")
    try:
        N._check_hashes(R.REG / cand)
        raise AssertionError("tampered files passed the hash check")
    except RuntimeError:
        pass
    try:
        R.promote(cand, override="should fail")
        raise AssertionError("a tampered version was promoted")
    except SystemExit:
        pass
    shutil.rmtree(tmp, ignore_errors=True)
    print("registry tests passed")


if __name__ == "__main__":
    main()
