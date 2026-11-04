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

    # the gate's skill test: both versions replayed on the same archived inputs, scored at the station
    import datetime as dt

    from .verify import db as vdb, windows as W
    vcon = vdb.connect(tmp / "verify.db")
    t0 = dt.date.fromisoformat(R.manifest(first)["trained_through"]) + dt.timedelta(days=10)
    for i in range(100):
        issue, label = t0 + dt.timedelta(days=i), t0 + dt.timedelta(days=i + 1)
        for m, off in (("gfs_seamless", 0.5), ("ecmwf_ifs025", -0.4), ("icon_seamless", 0.2)):
            rid = vcon.execute("INSERT INTO forecast_runs (provider, endpoint, upstream_model, model_name, location_id,"
                               " init_time_source, issue_date_ist, retrieval_time_utc, archive_class, served, source_sha256)"
                               " VALUES ('cropcast', 'live-log', ?, ?, 'Palakkad', 'unknown', ?, ?, 'as_issued', 0, ?)",
                               (m, m, issue.isoformat(), f"{issue}T01:30:00+00:00", f"t{i}{m}")).lastrowid
            for v, w, x in (("tmax", "TMAX_ISTDAY", 32 + off + (i % 5) / 5), ("tmin", "TMIN_ISTDAY", 23 + off),
                            ("precip", "RAIN_0830", max(0.0, 3 + off * 4 - i % 7))):
                s, e = W.bounds(w, label)
                vcon.execute("INSERT INTO forecast_values (forecast_run_id, variable, unit, accumulation_window, label_date,"
                             " valid_start_utc, valid_end_utc, lead_day, lead_type, value_type, value, aggregator_version)"
                             " VALUES (?, ?, 'x', ?, ?, ?, ?, 1, 'issue', 'raw', ?, '1')", (rid, v, w, label.isoformat(), s.isoformat(), e.isoformat(), x))
        for v, w, y in (("tmax", "TMAX_SYNOP12", 33 + (i % 3) / 2), ("tmin", "TMIN_SYNOP03", 23.4), ("precip", "RAIN_0830", float(i % 4))):
            s, e = W.bounds(w, label)
            vcon.execute("INSERT INTO weather_observations (source, source_category, station_id, location_id, variable, unit,"
                         " accumulation_window, label_date, period_start_utc, period_end_utc, value, qc_status, revision,"
                         " decoder_version, retrieval_time_utc) VALUES ('ogimet', 'station_direct', '43335', 'Palakkad', ?, 'x',"
                         " ?, ?, ?, ?, ?, 'passed', 1, 't', 'n')", (v, w, label.isoformat(), s.isoformat(), e.isoformat(), y))
    vcon.commit()
    crit = {"evaluation": {"min_days": 90, "buffer_days": 7}, "primary_noninferiority": {"tmax": 0.03, "tmin": 0.02, "precip": 0.10}}
    sk = R.skill(first, first, crit, con=vcon)
    assert sk["verdict"] == "non_inferior" and sk["eligible_days"] >= 90, sk
    assert all(abs(r["delta"]) < 1e-12 for r in sk["variables"].values()), sk  # a version against itself differs by 0
    assert R.skill(first, first, crit | {"evaluation": {"min_days": 200, "buffer_days": 7}}, con=vcon)["verdict"] == "insufficient_data"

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
