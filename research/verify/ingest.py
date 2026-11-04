"""Ingestion into the verification database (docs/audit/L_daily_ingestion_architecture.md).

- ingest_archive: the raw forecast archive (research/archive_raw.py): every Single Runs response (one model run, exact
  initialisation) and every response the 07:00 issue used. Only windows that start after the forecast was made are
  stored, so nothing partly observed is ever scored.
- ingest_live_log: the scheduled issues in backend/live_log.jsonl (the forecast farmers saw, and the raw model values
  it was made from). App requests are not a systematic sample and are left out.
- ingest_ogimet: IMD SYNOP reports (research/data/raw/ogimet_*.csv): each report text is kept once; a changed text for
  the same time gives a new observation revision, never an overwrite.
Every function is idempotent: a second run adds nothing.
"""
import csv
import datetime as dt
import gzip
import hashlib
import json

from . import synop, windows as W
from .db import REPO
from ..archive_raw import MODELS, ROOT as ARCHIVE_ROOT

UTC = dt.timezone.utc
IST = dt.timedelta(hours=5, minutes=30)
LIVE_LOG = REPO / "backend" / "live_log.jsonl"
OGIMET_DIR = REPO / "research" / "data" / "raw"
META_DOMAIN = {"gfs_seamless": "ncep_gfs013", "ecmwf_ifs025": "ecmwf_ifs025", "icon_seamless": "dwd_icon"}
SHORT = {"gfs": "gfs_seamless", "ecmwf": "ecmwf_ifs025", "icon": "icon_seamless"}
SERVED_WINDOW = {"tmax": "TMAX_ISTDAY", "tmin": "TMIN_ISTDAY"}  # the served product's windows (IST calendar day)
HAZARDS = {"tmax": ("heat_35", "heat_36"), "precip": ("heavy_rain_64", "rain_35", "rain_5", "rain_2.5", "dry_day")}


def _now():
    return dt.datetime.now(UTC).isoformat(timespec="seconds")


def _ts(s):
    t = dt.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _have(con, endpoint):
    return {r[0] for r in con.execute("SELECT DISTINCT source_sha256 FROM forecast_runs WHERE endpoint = ?", (endpoint,))}


def _run(con, **r):
    cols = ", ".join(r)
    cur = con.execute(f"INSERT OR IGNORE INTO forecast_runs ({cols}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    return cur.lastrowid if cur.rowcount else None


def _values(con, run_id, rows):
    con.executemany(
        "INSERT OR IGNORE INTO forecast_values (forecast_run_id, variable, unit, accumulation_window, label_date, valid_start_utc,"
        " valid_end_utc, lead_hours, lead_day, lead_type, value_type, value, quantiles_json, probabilities_json, aggregator_version)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [(run_id, *r) for r in rows])


def _iso(t):
    return t.isoformat(timespec="seconds")


def ingest_archive(con, root=None):
    root = root or ARCHIVE_ROOT
    f = root / "manifest.jsonl"
    if not f.exists():
        return {"runs": 0}
    recs = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            recs.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    body = lambda sha: json.loads(gzip.decompress((root / "objects" / sha[:2] / f"{sha}.json.gz").read_bytes()))
    meta = {}  # domain -> [(retrieved, init)]
    for r in recs:
        if r.get("kind") == "model_meta" and r.get("status") == 200:
            try:
                meta.setdefault(r["domain"], []).append((_ts(r["retrieved_utc"]), dt.datetime.fromtimestamp(
                    body(r["sha256"])["last_run_initialisation_time"], UTC)))
            except (KeyError, OSError, ValueError):
                pass
    have = {"single-runs": _have(con, "single-runs"), "forecast": _have(con, "forecast")}
    n = 0
    for r in recs:
        if r.get("status") != 200:
            continue
        if r.get("kind") == "single_run" and r.get("run_ok") and r["sha256"] not in have["single-runs"]:
            j = body(r["sha256"])
            init = _ts(r["run"])
            times = W.to_utc(j["hourly"]["time"], j.get("utc_offset_seconds"))
            rows = [(v, u, w, d.isoformat(), _iso(s), _iso(e), (e - init).total_seconds() / 3600,
                     int((s - init).total_seconds() // 86400) + 1, "init", "raw", x, None, None, W.AGG_VERSION)
                    for v, w, d, s, e, x, u in W.derive(times, j["hourly"]) if s >= init]
            rid = _run(con, provider="open-meteo", endpoint="single-runs", upstream_model=r["model"], model_name=r["model"],
                       location_id=r["location"], init_time_utc=_iso(init), init_time_source="request",
                       retrieval_time_utc=r["retrieved_utc"], archive_class="backfilled" if r.get("retrieved_late") else "as_issued",
                       source_sha256=r["sha256"], cell_lat=j.get("latitude"), cell_lon=j.get("longitude"),
                       cell_elevation_m=j.get("elevation"))
            if rid:
                _values(con, rid, rows)
                n += 1
        elif r.get("kind") == "forecast_used" and r["sha256"] not in have["forecast"]:
            j = body(r["sha256"])
            h = j.get("hourly", {})
            got = _ts(r["retrieved_utc"])
            issue = (got + IST).date()
            times = W.to_utc(h.get("time", []), j.get("utc_offset_seconds"))
            utc = not j.get("utc_offset_seconds")
            for m in MODELS:
                series = {b: h[f"{b}_{m}"] for b in ("temperature_2m", "precipitation") if f"{b}_{m}" in h}
                if not series:
                    continue  # e.g. the best-match wind and humidity request
                # rain from the UTC response only (its stamps are on the gauge window's hours); temperature from either
                wins = ("RAIN_0830",) if utc else ("TMAX_SYNOP12", "TMIN_SYNOP03", "TMAX_ISTDAY", "TMIN_ISTDAY")
                series = {"precipitation": series["precipitation"]} if utc and "precipitation" in series else \
                         {"temperature_2m": series["temperature_2m"]} if "temperature_2m" in series else {}
                init = max((i for t, i in meta.get(META_DOMAIN[m], []) if t <= got), default=None)
                rows = [(v, u, w, d.isoformat(), _iso(s), _iso(e), (e - init).total_seconds() / 3600 if init else None,
                         (d - issue).days, "issue", "raw", x, None, None, W.AGG_VERSION)
                        for v, w, d, s, e, x, u in W.derive(times, series, wins) if s >= got and (d - issue).days >= 1]
                rid = _run(con, provider="open-meteo", endpoint="forecast", upstream_model=m, model_name=m,
                           location_id=r.get("location"), init_time_utc=_iso(init) if init else None,
                           init_time_source="metadata" if init else "unknown", issue_date_ist=issue.isoformat(),
                           retrieval_time_utc=r["retrieved_utc"], archive_class="as_issued", source_sha256=r["sha256"],
                           cell_lat=j.get("latitude"), cell_lon=j.get("longitude"), cell_elevation_m=j.get("elevation"))
                if rid:
                    _values(con, rid, rows)
                    n += 1
    con.commit()
    return {"runs": n}


def ingest_live_log(con, path=None):
    path = path or LIVE_LOG
    if not path.exists():
        return {"issues": 0}
    have = _have(con, "live-log")
    n = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("source") not in ("scheduled", "shadow"):
                continue
            sha = hashlib.sha256(line.encode("utf-8")).hexdigest()
            if sha in have:
                continue
            methods = rec.get("methods") or {}
            shadow = rec.get("source") == "shadow"
            served = not shadow and rec.get("refitted_at") and set(methods.values()) == {"emos"}
            legacy = "legacy:" + "+".join(f"{k}={v}" for k, v in sorted(methods.items()))
            name = f"shadow:{rec.get('method')}" if shadow else "served" if served else legacy
            version = f"{json.dumps(methods, sort_keys=True)}|trained_through={rec.get('trained_through')}|refitted_at={rec.get('refitted_at')}"
            got = rec.get("logged_utc") or f"{rec['issued']}T01:30:00+00:00"  # older lines: the 07:00 IST run
            rain_w = "RAIN_0830" if rec.get("rain_window") == "0830" else "RAIN_UNKNOWN"  # unknown: never matched
            common = dict(provider="cropcast", endpoint="live-log", location_id=rec["location"], init_time_source="unknown",
                          issue_date_ist=rec["issued"], retrieval_time_utc=got, archive_class="as_issued", source_sha256=sha)
            served_rows, raw_rows = [], {m: [] for m in SHORT}
            for d in rec.get("days", []):
                label = dt.date.fromisoformat(d["date"])
                for v, q in d.get("quantiles", {}).items():
                    w = SERVED_WINDOW.get(v, rain_w)
                    s, e = W.bounds(w if w != "RAIN_UNKNOWN" else "TMAX_ISTDAY", label)
                    probs = {k: d["hazards"][k] for k in HAZARDS.get(v, ()) if k in d.get("hazards", {})}
                    q19 = d.get("q19", {}).get(v)
                    served_rows.append((v, W.UNITS[v], w, label.isoformat(), _iso(s), _iso(e), None, d["lead"], "issue",
                                        "distribution", q.get("p50"), json.dumps(q19) if q19 else None,
                                        json.dumps(probs) if probs else None, W.AGG_VERSION))
                    for m, x in (d.get("raw", {}).get(v) or {}).items():
                        if m in raw_rows and x is not None:
                            raw_rows[m].append((v, W.UNITS[v], w, label.isoformat(), _iso(s), _iso(e), None, d["lead"],
                                                "issue", "raw", x, None, None, W.AGG_VERSION))
            rid = _run(con, upstream_model="gfs+ecmwf+icon", model_name=name, model_version=version, served=0 if shadow else 1, **common)
            if rid:
                _values(con, rid, served_rows)
                n += 1
            for m, rows in ({} if shadow else raw_rows).items():
                rid = _run(con, upstream_model=SHORT[m], model_name=SHORT[m], model_version=None, served=0, **common)
                if rid:
                    _values(con, rid, rows)
    con.commit()
    return {"issues": n}


ERA5_API = "https://archive-api.open-meteo.com/v1/archive"


def ingest_era5(con, days=21, today=None):
    """ERA5 (reanalysis, never a station measurement) at every location, hourly so every window is exact. ERA5T comes
    about 5 days behind and is replaced by final ERA5 later: a changed value is a new revision. The raw responses go to
    the raw archive (kind 'era5')."""
    from .. import archive_raw
    today = today or dt.datetime.now(UTC).date()
    start, end = today - dt.timedelta(days=days), today - dt.timedelta(days=5)
    latest = {}
    for r in con.execute("SELECT id, location_id, variable, accumulation_window, label_date, revision, value FROM"
                         " weather_observations WHERE source = 'era5' ORDER BY revision"):
        latest[(r[1], r[2], r[3], r[4])] = (r[0], r[5], r[6])
    n = 0
    for loc, lat, lon in archive_raw.locations():
        params = dict(latitude=lat, longitude=lon, start_date=start.isoformat(), end_date=end.isoformat(), models="era5",
                      hourly="temperature_2m,precipitation,relative_humidity_2m,wind_speed_10m,pressure_msl", timezone="GMT")
        r, err = archive_raw._get(ERA5_API, params)
        archive_raw.save("era5", ERA5_API, params, r, err, location=loc)
        if r is None or r.status_code != 200:
            continue
        j = r.json()
        for var, w, d, s, e, x, unit in W.derive(W.to_utc(j["hourly"]["time"], j.get("utc_offset_seconds")), j["hourly"]):
            key = (loc, var, w, d.isoformat())
            prev = latest.get(key)
            if prev and abs(prev[2] - x) < 1e-6:
                continue
            rev = prev[1] + 1 if prev else 1
            status, flags = synop.qc(var, x)
            cur = con.execute(
                "INSERT INTO weather_observations (source, source_category, station_id, location_id, variable, unit,"
                " accumulation_window, label_date, period_start_utc, period_end_utc, value, qc_status, qc_flags, revision,"
                " supersedes_id, raw_report_id, decoder_version, retrieval_time_utc) VALUES"
                " ('era5', 'reanalysis', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                (f"era5:{loc}", loc, var, unit, w, d.isoformat(), _iso(s), _iso(e), x, status, flags, rev,
                 prev[0] if prev else None, f"era5-{W.AGG_VERSION}", _now()))
            latest[key] = (cur.lastrowid, rev, x)
            n += 1
    con.commit()
    return {"observations": n}


def ingest_ogimet(con, folder=None):
    folder = folder or OGIMET_DIR
    n_rep = n_obs = 0
    for wmo, loc in synop.STATIONS.items():
        f = folder / f"ogimet_{wmo}.csv"
        if not f.exists():
            continue
        have = {(r[0], r[1]) for r in con.execute("SELECT report_time_utc, sha256 FROM raw_reports WHERE station_id = ?", (wmo,))}
        latest = {}
        for r in con.execute("SELECT o.id, o.variable, o.accumulation_window, o.label_date, o.revision, o.value, rr.sha256 FROM "
                             "weather_observations o LEFT JOIN raw_reports rr ON rr.id = o.raw_report_id WHERE o.station_id = ? "
                             "ORDER BY o.revision", (wmo,)):
            latest[(r[1], r[2], r[3])] = (r[0], r[4], r[5], r[6])
        with open(f, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        for row in rows:
            t = dt.datetime.fromisoformat(row["time"]).replace(tzinfo=UTC)
            rep = row["report"]
            sha = hashlib.sha256(rep.encode("utf-8")).hexdigest()
            ts = _iso(t)
            if (ts, sha) in have:
                continue
            cur = con.execute("INSERT INTO raw_reports (source, station_id, report_time_utc, report, sha256, first_seen_utc)"
                              " VALUES ('ogimet', ?, ?, ?, ?, ?)", (wmo, ts, rep, sha, _now()))
            rr_id, n_rep = cur.lastrowid, n_rep + 1
            have.add((ts, sha))
            for var, w, d, val, unit, cat in synop.observations(t, rep):
                key = (var, w, d.isoformat())
                prev = latest.get(key)
                if prev and (prev[3] == sha or prev[2] == val):
                    continue  # the same report, or a re-sent report with the same value
                rev = prev[1] + 1 if prev else 1
                s, e = W.bounds(w, d)
                status, flags = synop.qc(var, val)
                cur = con.execute(
                    "INSERT INTO weather_observations (source, source_category, station_id, location_id, variable, unit,"
                    " accumulation_window, label_date, period_start_utc, period_end_utc, value, qc_status, qc_flags, revision,"
                    " supersedes_id, raw_report_id, decoder_version, retrieval_time_utc) VALUES"
                    " ('ogimet', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (cat, wmo, loc, var, unit, w, d.isoformat(), _iso(s), _iso(e), val, status, flags, rev,
                     prev[0] if prev else None, rr_id, synop.DECODER_VERSION, _now()))
                latest[key] = (cur.lastrowid, rev, val, sha)
                n_obs += 1
    con.commit()
    return {"reports": n_rep, "observations": n_obs}
