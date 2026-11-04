"""The verification database (docs/audit/L_daily_ingestion_architecture.md section 10): SQLite, WAL mode.

Archive tables are append-only (a trigger rejects UPDATE and DELETE): a forecast or observation, once stored, is never
changed; a corrected observation is a new row with revision + 1 and supersedes_id. The file lives in the gitignored
archive folder (CROPCAST_DB overrides it).
"""
import os
import sqlite3
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DB = Path(os.environ.get("CROPCAST_DB", REPO / "archive" / "cropcast.db"))
APPEND_ONLY = ("forecast_runs", "forecast_values", "raw_reports", "weather_observations", "forecast_verification",
               "verification_status_history", "ingestion_runs", "alerts")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingestion_runs (
  id INTEGER PRIMARY KEY, job TEXT NOT NULL, started_utc TEXT NOT NULL, code_commit TEXT, summary_json TEXT);

CREATE TABLE IF NOT EXISTS forecast_runs (
  id INTEGER PRIMARY KEY,
  provider TEXT NOT NULL,            -- 'open-meteo' | 'cropcast'
  endpoint TEXT NOT NULL,            -- 'single-runs' | 'forecast' | 'live-log'
  upstream_model TEXT NOT NULL,      -- gfs_seamless, ecmwf_ifs025, icon_seamless; CropCast rows: the NWP models used
  model_name TEXT NOT NULL,          -- NWP: = upstream_model; CropCast: 'served' or 'legacy:<methods>'
  model_version TEXT,
  location_id TEXT NOT NULL,
  init_time_utc TEXT, init_time_source TEXT NOT NULL CHECK (init_time_source IN ('request','metadata','unknown')),
  issue_date_ist TEXT,               -- the farmer-issue date (CropCast issue and the responses it used)
  retrieval_time_utc TEXT NOT NULL,
  archive_class TEXT NOT NULL CHECK (archive_class IN ('as_issued','backfilled','reconstruction','research_oof')),
  served INTEGER NOT NULL DEFAULT 0,
  source_sha256 TEXT NOT NULL,       -- raw response (or live-log line) this row was read from
  cell_lat REAL, cell_lon REAL, cell_elevation_m REAL,
  UNIQUE (provider, endpoint, model_name, upstream_model, location_id, source_sha256));

CREATE TABLE IF NOT EXISTS forecast_values (
  id INTEGER PRIMARY KEY, forecast_run_id INTEGER NOT NULL REFERENCES forecast_runs(id),
  variable TEXT NOT NULL, unit TEXT NOT NULL, accumulation_window TEXT NOT NULL, label_date TEXT NOT NULL,
  valid_start_utc TEXT NOT NULL, valid_end_utc TEXT NOT NULL, lead_hours REAL, lead_day INTEGER,
  lead_type TEXT NOT NULL CHECK (lead_type IN ('issue','init')),
  value_type TEXT NOT NULL CHECK (value_type IN ('raw','distribution')),
  value REAL, quantiles_json TEXT, probabilities_json TEXT, aggregator_version TEXT NOT NULL,
  UNIQUE (forecast_run_id, variable, accumulation_window, label_date, value_type));

CREATE TABLE IF NOT EXISTS raw_reports (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, station_id TEXT NOT NULL, report_time_utc TEXT NOT NULL,
  report TEXT NOT NULL, sha256 TEXT NOT NULL, first_seen_utc TEXT NOT NULL,
  UNIQUE (source, station_id, report_time_utc, sha256));

CREATE TABLE IF NOT EXISTS weather_observations (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL,
  source_category TEXT NOT NULL CHECK (source_category IN
      ('station_direct','rain_gauge','gridded_observation','satellite_estimate','reanalysis','model_derived')),
  station_id TEXT NOT NULL, location_id TEXT NOT NULL,
  variable TEXT NOT NULL, unit TEXT NOT NULL, accumulation_window TEXT NOT NULL, label_date TEXT NOT NULL,
  period_start_utc TEXT NOT NULL, period_end_utc TEXT NOT NULL, value REAL,
  qc_status TEXT NOT NULL CHECK (qc_status IN ('passed','flagged','failed')), qc_flags TEXT,
  revision INTEGER NOT NULL DEFAULT 1, supersedes_id INTEGER REFERENCES weather_observations(id),
  raw_report_id INTEGER REFERENCES raw_reports(id), decoder_version TEXT NOT NULL, retrieval_time_utc TEXT NOT NULL,
  UNIQUE (source, station_id, variable, accumulation_window, label_date, revision));

CREATE TABLE IF NOT EXISTS forecast_verification (
  id INTEGER PRIMARY KEY, forecast_value_id INTEGER NOT NULL REFERENCES forecast_values(id),
  observation_id INTEGER NOT NULL REFERENCES weather_observations(id), observation_revision INTEGER NOT NULL,
  reference_source TEXT NOT NULL, reference_category TEXT NOT NULL,
  match_class TEXT NOT NULL CHECK (match_class IN ('exact','TEMP_DAY_APPROX')),
  forecast REAL, observed REAL, error REAL, absolute_error REAL, squared_error REAL, crps REAL, pit REAL,
  in80 INTEGER, in90 INTEGER, events_json TEXT, metric_code_version TEXT NOT NULL, created_utc TEXT NOT NULL,
  UNIQUE (forecast_value_id, observation_id, metric_code_version));

CREATE TABLE IF NOT EXISTS verification_status_history (
  id INTEGER PRIMARY KEY, forecast_value_id INTEGER NOT NULL REFERENCES forecast_values(id),
  reference_source TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('awaiting_observation','observation_received','qc_pending','verified',
                                         'rejected','revised_observation_available')),
  reason TEXT, verification_id INTEGER REFERENCES forecast_verification(id), at_utc TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS data_quality_reports (
  id INTEGER PRIMARY KEY, report_date TEXT NOT NULL, created_utc TEXT NOT NULL, json TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY, raised_utc TEXT NOT NULL, kind TEXT NOT NULL, level TEXT NOT NULL CHECK (level IN ('amber','red')),
  subject TEXT NOT NULL, detail_json TEXT, UNIQUE (kind, subject));

CREATE INDEX IF NOT EXISTS fv_key ON forecast_values (variable, accumulation_window, label_date);
CREATE INDEX IF NOT EXISTS fr_loc ON forecast_runs (location_id, model_name, archive_class);
CREATE INDEX IF NOT EXISTS wo_key ON weather_observations (location_id, variable, accumulation_window, label_date);
CREATE INDEX IF NOT EXISTS vs_fv ON verification_status_history (forecast_value_id, reference_source, id);
CREATE INDEX IF NOT EXISTS fver_fv ON forecast_verification (forecast_value_id);
"""


def connect(path=None):
    path = Path(path or DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    for t in APPEND_ONLY:  # an archived row is never changed or removed
        con.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_update BEFORE UPDATE ON {t} BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END")
        con.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_delete BEFORE DELETE ON {t} BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END")
    return con


def connect_readonly(path=None):
    """For the API: read-only, so a web request can never write the archive."""
    path = Path(path or DB)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    return con
