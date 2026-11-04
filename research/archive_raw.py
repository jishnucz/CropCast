"""Append-only raw archive of NWP forecasts as issued (docs/audit/P_implementation_roadmap.md, S4).

Stores Open-Meteo responses exactly as received, never parsed or overwritten:
  archive/raw/objects/<sha[:2]>/<sha256>.json.gz   the body, content-addressed (a repeat is a no-op)
  archive/raw/manifest.jsonl                       one line per retrieval: time, URL, parameters, status, hash, run, ...
Three kinds of record:
  single_run       one complete model run by its UTC initialisation (Single Runs API), for every location and model
  forecast_used    every response the scheduled 07:00 issue actually used (hook set by research.update)
  model_meta       each model's last_run_initialisation/availability time (free: not counted against the quota)

Usage: python -m research.archive_raw              model metadata + every 00/12 UTC run of the last 3 days not yet archived
       python -m research.archive_raw --since 2026-04-02 --max-calls 4000    backfill (confirm terms first; see audit L 6)
Runs before ~09 h after initialisation are not complete everywhere: ECMWF IFS 0.25 00 UTC reached Open-Meteo at
08:07 UTC on 2026-11-04 (its meta.json), so a run counts as ready 9 h after initialisation.
The folder is set by CROPCAST_ARCHIVE (default: <repo>/archive). Archive class of every record: as issued by the
provider; a run fetched more than 12 h after it was ready is marked retrieved_late (audit L 5).
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("CROPCAST_ARCHIVE", REPO / "archive")) / "raw"
SINGLE = "https://single-runs-api.open-meteo.com/v1/forecast"
META = "https://api.open-meteo.com/data/{}/static/meta.json"
MODELS = ("gfs_seamless", "ecmwf_ifs025", "icon_seamless")  # as served (backend/nwp_advisory.py MODEL_IDS)
META_DOMAINS = ("ncep_gfs013", "ncep_gfs025", "ecmwf_ifs025", "dwd_icon")
HOURLY = ("temperature_2m,precipitation,relative_humidity_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,"
          "wind_gusts_10m,surface_pressure,pressure_msl")
READY_H, CYCLE_H, CATCH_UP_H = 9, 12, 72
VERSION = "1"


def locations():
    with open(REPO / "backend" / "nwp_models" / "locations.csv", encoding="utf-8") as f:
        return [(r["location"], float(r["latitude"]), float(r["longitude"])) for r in csv.DictReader(f)]


def runs_between(start, end):
    """00 and 12 UTC initialisations t with start <= t and t + READY_H <= end."""
    t = start.replace(hour=(start.hour // CYCLE_H) * CYCLE_H, minute=0, second=0, microsecond=0)
    t += dt.timedelta(hours=CYCLE_H) if t < start else dt.timedelta(0)
    out = []
    while t + dt.timedelta(hours=READY_H) <= end:
        out.append(t)
        t += dt.timedelta(hours=CYCLE_H)
    return out


def save(kind, url, params, response=None, error=None, **meta):
    """Write the body once (content-addressed) and append one manifest line. Returns the manifest record."""
    now = dt.datetime.now(dt.timezone.utc)
    rec = {"retrieved_utc": now.isoformat(timespec="seconds"), "kind": kind, "url": url, "params": params,
           "script_version": VERSION} | meta
    if response is not None:
        body = response.content
        sha = hashlib.sha256(body).hexdigest()
        path = ROOT / "objects" / sha[:2] / f"{sha}.json.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0))  # never overwrite
            with os.fdopen(fd, "wb") as f:
                f.write(gzip.compress(body))
            dup = False
        except FileExistsError:
            dup = True
        rec |= {"status": response.status_code, "headers": {k: response.headers.get(k) for k in ("Date", "Content-Type")},
                "sha256": sha, "bytes": len(body), "duplicate": dup}
    else:
        rec |= {"status": None, "error": error}
    ROOT.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def hook(context):
    """For backend/nwp_advisory.ARCHIVE_HOOK: archive a response the app used, with who used it."""
    return lambda url, params, response: save("forecast_used", url, params, response, **context)


def _get(url, params, tries=4):
    r, err = None, None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=90)
            if r.status_code < 500 and r.status_code != 429:
                return r, None
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            r, err = None, type(e).__name__
        time.sleep(5 * (i + 1) * (3 if r is not None and r.status_code == 429 else 1))
    return r, err


def archived_keys():
    """(run, model, location) already stored with a complete, matching run."""
    keys = set()
    f = ROOT / "manifest.jsonl"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(line)
            except json.JSONDecodeError:
                continue
            if x.get("kind") == "single_run" and x.get("status") == 200 and x.get("run_ok"):
                keys.add((x["run"], x["model"], x["location"]))
    return keys


def archive_meta():
    for d in META_DOMAINS:
        r, err = _get(META.format(d), {})
        save("model_meta", META.format(d), {}, r, err, domain=d)


def archive_runs(runs, max_calls=10**9):
    done, calls, have = 0, 0, archived_keys()
    now = dt.datetime.now(dt.timezone.utc)
    for run in runs:
        run_s = run.strftime("%Y-%m-%dT%H:%M")
        for loc, lat, lon in locations():
            for model in MODELS:
                if (run_s, model, loc) in have:
                    continue
                if calls >= max_calls:
                    return done, calls
                params = dict(latitude=lat, longitude=lon, hourly=HOURLY, models=model, run=run_s, timezone="GMT",
                              forecast_days=8)
                r, err = _get(SINGLE, params)
                calls += 1
                checks = {}
                if r is not None and r.status_code == 200:
                    try:
                        j = r.json()
                        t = j["hourly"]["time"]
                        checks = {"run_ok": t[0] == run_s and j.get("utc_offset_seconds") == 0, "hours": len(t),
                                  "cell_lat": j.get("latitude"), "cell_lon": j.get("longitude"), "elevation": j.get("elevation")}
                    except (ValueError, KeyError, IndexError):
                        checks = {"run_ok": False}
                late = (now - run).total_seconds() / 3600 - READY_H > 12
                save("single_run", SINGLE, params, r, err, model=model, run=run_s, location=loc, retrieved_late=late, **checks)
                done += bool(checks.get("run_ok"))
                time.sleep(0.5)  # well under 600 calls a minute (open-meteo.com/en/terms)
    return done, calls


def self_check():
    import tempfile
    global ROOT
    u = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc)
    assert runs_between(u("2026-11-02T01:30"), u("2026-11-04T09:00")) == [u("2026-11-02T12:00"), u("2026-11-03T00:00"),
                                                                          u("2026-11-03T12:00"), u("2026-11-04T00:00")]
    assert runs_between(u("2026-11-04T08:59"), u("2026-11-04T08:59")) == []
    saved, ROOT = ROOT, Path(tempfile.mkdtemp())
    try:
        class R:
            status_code, content, headers = 200, b'{"x": 1}', {"Date": "d"}
        a, b = save("test", "u", {}, R()), save("test", "u", {}, R())
        assert not a["duplicate"] and b["duplicate"] and a["sha256"] == b["sha256"]
        assert len(list((ROOT / "objects").rglob("*.json.gz"))) == 1
        assert len((ROOT / "manifest.jsonl").read_text(encoding="utf-8").splitlines()) == 2
        assert gzip.decompress((ROOT / "objects" / a["sha256"][:2] / f"{a['sha256']}.json.gz").read_bytes()) == R.content
    finally:
        ROOT = saved


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="archive every run from this date (UTC) that is not stored yet")
    ap.add_argument("--max-calls", type=int, default=10**9)
    a = ap.parse_args(argv)
    self_check()
    now = dt.datetime.now(dt.timezone.utc)
    start = (dt.datetime.fromisoformat(a.since).replace(tzinfo=dt.timezone.utc) if a.since
             else now - dt.timedelta(hours=CATCH_UP_H))
    archive_meta()
    done, calls = archive_runs(runs_between(start, now), a.max_calls)
    print(f"archived {done} run responses ({calls} calls) into {ROOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
