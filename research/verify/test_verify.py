"""Tests for the verification pipeline (docs/audit/M_verification_engine.md section 10). Temporary files only.
Run: python -m research.verify.test_verify
"""
import datetime as dt
import gzip
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from . import db, imerg, ingest, match, report, synop, windows

UTC = dt.timezone.utc


def _archive(root, model="ecmwf_ifs025", run="2026-11-04T00:00", location="Palakkad", rain=1.0, retrieved="2026-11-04T09:00:00+00:00"):
    t0 = dt.datetime.fromisoformat(run)
    times = [(t0 + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(192)]
    body = json.dumps({"latitude": 10.75, "longitude": 76.75, "elevation": 85.0, "utc_offset_seconds": 0, "hourly": {
        "time": times, "temperature_2m": [25.0 + (i % 24) / 4 for i in range(192)], "precipitation": [rain] * 192,
        "relative_humidity_2m": [80.0] * 192, "wind_speed_10m": [7.2] * 192, "pressure_msl": [1010.0] * 192}}).encode()
    sha = hashlib.sha256(body).hexdigest()
    (root / "objects" / sha[:2]).mkdir(parents=True, exist_ok=True)
    (root / "objects" / sha[:2] / f"{sha}.json.gz").write_bytes(gzip.compress(body))
    with open(root / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"retrieved_utc": retrieved, "kind": "single_run", "status": 200, "sha256": sha, "model": model,
                            "run": run, "location": location, "run_ok": True, "retrieved_late": False}) + "\n")


def _nc4(rate, lats, lons, units="mm/hr"):
    """An IMERG-like netCDF-4 subset: /Grid/precipitation [time][lon][lat], as the OPeNDAP service returns."""
    import h5py
    import numpy as np
    b = io.BytesIO()
    with h5py.File(b, "w") as f:
        g = f.create_group("Grid")
        g["lat"], g["lon"] = np.array(lats), np.array(lons)
        g.create_dataset("precipitation", data=np.full((1, len(lons), len(lats)), rate, dtype="f4")).attrs["units"] = units
    return b.getvalue()


class _Session:  # stands in for the Earthdata session: every request gets the same answer
    def __init__(self, code, content=b""):
        self.code, self.content, self.calls = code, content, 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return type("R", (), {"status_code": self.code, "content": self.content, "text": ""})()


def main():
    windows.self_check()
    synop.self_check()
    tmp = Path(tempfile.mkdtemp(prefix="cropcast_verify_"))
    con = db.connect(tmp / "t.db")

    # append-only archive: updates and deletes are refused by the database itself
    con.execute("INSERT INTO raw_reports (source, station_id, report_time_utc, report, sha256, first_seen_utc) VALUES"
                " ('t', '1', 'x', 'r', 's', 'n')")
    for sql in ("UPDATE raw_reports SET report = 'changed'", "DELETE FROM raw_reports"):
        try:
            con.execute(sql)
            raise AssertionError(f"append-only broken: {sql}")
        except sqlite3.DatabaseError:
            pass

    # idempotent ingestion of the raw archive; only windows starting after the run's start are stored
    root = tmp / "raw"
    root.mkdir()
    _archive(root)
    assert ingest.ingest_archive(con, root)["runs"] == 1 and ingest.ingest_archive(con, root)["runs"] == 0
    first = con.execute("SELECT MIN(valid_start_utc) FROM forecast_values").fetchone()[0]
    assert first >= "2026-11-04T00:00:00+00:00", first
    lead = con.execute("SELECT lead_day, lead_hours FROM forecast_values WHERE accumulation_window = 'RAIN_0830' AND"
                       " label_date = '2026-11-04'").fetchone()
    assert lead["lead_day"] == 1 and lead["lead_hours"] == 27.0, dict(lead)  # window 03 UTC 4 Nov .. 03 UTC 5 Nov
    assert con.execute("SELECT value FROM forecast_values WHERE variable = 'wind' LIMIT 1").fetchone()[0] == 2.0  # 7.2 km/h

    # observations: a SYNOP report gives the 08:30 rain of the previous day and the minimum of the day
    ogi = tmp / "ogi"
    ogi.mkdir()
    rep = "AAXX 05034 43335 11896 49901 10256 20223 40097 333 20228 70052="  # 03 UTC 5 Nov: Tmin 22.8, 24 h rain 5.2 mm
    (ogi / "ogimet_43335.csv").write_text("time,report\n2026-11-05T03:00," + rep + "\n", encoding="utf-8")
    assert ingest.ingest_ogimet(con, ogi)["observations"] >= 2 and ingest.ingest_ogimet(con, ogi)["observations"] == 0
    o = con.execute("SELECT value, revision, source_category FROM weather_observations WHERE variable = 'precip'").fetchone()
    assert o["value"] == 5.2 and o["revision"] == 1 and o["source_category"] == "rain_gauge"
    # a corrected report for the same time is a new revision; the first stays
    (ogi / "ogimet_43335.csv").write_text("time,report\n2026-11-05T03:00," + rep.replace("70052", "70061") + "\n", encoding="utf-8")
    ingest.ingest_ogimet(con, ogi)
    revs = con.execute("SELECT revision, value FROM weather_observations WHERE variable = 'precip' ORDER BY revision").fetchall()
    assert [tuple(r) for r in revs] == [(1, 5.2), (2, 6.1)], [tuple(r) for r in revs]

    # IMERG Late: 48 half-hours summed over RAIN_0830, only when all are published; a refusal names the fix
    assert imerg.window_total([1.0] * 48) == 24.0 and imerg.window_total([1.0] * 47) is None
    assert imerg.window_total([1.0] * 47 + [-9999.9]) is None and imerg.window_total([1.0] * 47 + [float("nan")]) is None
    s0, e0 = windows.bounds("RAIN_0830", dt.date(2026, 11, 4))
    ents = [{"title": f"GPM_3IMERGHHL.07:3B-HHR-L.x.{k:04d}.{v}.HDF5", "links": [{"href": f"{imerg.OPENDAP}g{k}{v}"}],
             "time_start": (s0 + dt.timedelta(minutes=30 * k)).strftime("%Y-%m-%dT%H:%M:%S.000Z")}
            for k in range(-1, 49) for v in ("V07B", "V07C")]
    gr = imerg.pick(ents, s0, e0)
    assert len(gr) == 48 and min(gr) == s0 and all(n.endswith("V07C.HDF5") for _, n in gr.values())  # window only, newer version
    locs = [("Palakkad", 10.78, 76.65), ("Thrissur", 10.517, 76.217)]
    ib, jb = imerg.box(locs)
    lats = [round(-89.95 + 0.1 * j, 2) for j in range(jb[0], jb[1] + 1)]
    lons = [round(-179.95 + 0.1 * i, 2) for i in range(ib[0], ib[1] + 1)]
    try:
        imerg.read(_nc4(1.0, lats, lons, units="mm"))
        raise AssertionError("wrong units accepted")
    except ValueError:
        pass
    find = lambda d: gr if d == dt.date(2026, 11, 4) else {}
    refused = imerg.ingest_imerg(con, today=dt.date(2026, 11, 6), session=_Session(403), find=find, save=lambda *a, **k: None, locs=locs)
    assert imerg.APPROVE in refused["skipped"], refused
    ok = _Session(200, _nc4(2.0, lats, lons))
    assert imerg.ingest_imerg(con, today=dt.date(2026, 11, 6), session=ok, find=find, save=lambda *a, **k: None, locs=locs) == {"observations": 2}
    calls = ok.calls
    assert imerg.ingest_imerg(con, today=dt.date(2026, 11, 6), session=ok, find=find, save=lambda *a, **k: None, locs=locs) == {"observations": 0}
    assert ok.calls == calls  # a stored window is not fetched again
    o = con.execute("SELECT value, source_category, station_id FROM weather_observations WHERE source = 'imerg_late' AND"
                    " location_id = 'Palakkad'").fetchone()
    assert (o["value"], o["source_category"]) == (48.0, "satellite_estimate") and o["station_id"] == "imerg:Palakkad@10.75,76.65", dict(o)
    assert match.obs_window("RAIN_0830", "imerg_late") == ("RAIN_0830", "exact") and match.obs_window("TMAX_ISTDAY", "imerg_late") is None

    # matching: same window only; the forecast's 24 x 1 mm on 4 Nov is scored against revision 2 (6.1 mm)
    c = match.match(con, now=dt.datetime(2026, 11, 6, tzinfo=UTC))
    assert c["verified"] >= 1, c
    v = con.execute("SELECT v.forecast, v.observed, v.observation_revision, v.match_class FROM forecast_verification v JOIN"
                    " forecast_values fv ON fv.id = v.forecast_value_id WHERE fv.accumulation_window = 'RAIN_0830' AND"
                    " v.reference_source = 'ogimet'").fetchone()
    assert (v["forecast"], v["observed"], v["observation_revision"], v["match_class"]) == (24.0, 6.1, 2, "exact"), dict(v)
    v = con.execute("SELECT v.forecast, v.observed, v.reference_category FROM forecast_verification v JOIN forecast_values fv ON"
                    " fv.id = v.forecast_value_id WHERE v.reference_source = 'imerg_late'").fetchone()
    assert (v["forecast"], v["observed"], v["reference_category"]) == (24.0, 48.0, "satellite_estimate"), dict(v)  # never pooled
    assert match.obs_window("RAIN_UNKNOWN") is None and match.obs_window("RAIN_OM_ISTDAY") is None  # never against gauges
    assert match.obs_window("TMAX_ISTDAY") == ("TMAX_SYNOP12", "TEMP_DAY_APPROX")
    assert match.obs_window("TMAX_ISTDAY", "era5") == ("TMAX_ISTDAY", "exact")  # reanalysis is hourly: exact window
    assert match.obs_window("RAIN_UNKNOWN", "era5") is None
    # a second run changes nothing; a forecast with no observation by the deadline is rejected, never estimated
    assert match.match(con, now=dt.datetime(2026, 11, 6, tzinfo=UTC))["verified"] == 0
    late = match.match(con, now=dt.datetime(2026, 12, 31, tzinfo=UTC))
    assert late["rejected"] > 0 and late["verified"] == 0, late

    # status machine
    match.check_transition(None, "awaiting_observation")
    match.check_transition("verified", "revised_observation_available")
    for cur, new in (("verified", "awaiting_observation"), ("rejected", "verified"), ("awaiting_observation", "revised_observation_available")):
        try:
            match.check_transition(cur, new)
            raise AssertionError(f"{cur} -> {new} allowed")
        except ValueError:
            pass

    # summaries obey the minimum-sample rules; a comparison on too few days decides nothing
    s = report.summary(con)["rows"]
    assert s and all(r["sample_rule"] == "hidden" for r in s)
    assert report.compare(con, "ecmwf_ifs025", "gfs_seamless", "precip")["verdict"] == "insufficient_data"
    assert report.days_needed(-0.0044, 0.497) > 90000  # EMOS vs QRNN, Tmax (audit Q, risk 9)
    # calibration drift: coverage of the last 60 days, only from 100 pairs
    pairs = [{"in80": i % 2, "label_date": "2026-11-01"} for i in range(100)]
    assert report.coverage80(pairs, dt.date(2026, 11, 4)) == 0.5
    assert report.coverage80(pairs[:99], dt.date(2026, 11, 4)) is None
    assert report.coverage80(pairs, dt.date(2027, 1, 30)) is None  # older than 60 days
    raised = report.drift(con, today=dt.date(2026, 11, 6))  # the fixture archives ECMWF only; one day of pairs
    assert raised == ["gfs_seamless", "icon_seamless"], raised  # two models missing, no drift from one day

    # the event thresholds are the app's
    sys.path.insert(0, str(db.REPO / "backend"))
    import nwp_advisory
    assert match.EVENTS == nwp_advisory.EVENTS, "event thresholds differ from the app's"
    print("verification tests passed")


if __name__ == "__main__":
    main()
