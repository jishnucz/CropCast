# L. Daily ingestion architecture: archiving forecasts as issued and collecting observations as they appear

Design only; nothing here is implemented. File and function names are proposals, marked **[new]**, **[modify]** or **[existing]**. Evidence for the current state is in [Q](Q_current_state_audit.md); external sources (S-numbers) are listed in [K](K_competitor_benchmark.md#sources).

## Contents

1. Principles
2. Forecast collection
3. What is stored for every forecast value
4. Observation collection
5. Archive classes: as issued, backfilled, reconstruction
6. Backfill
7. Validation, retries and failure handling
8. Hosting, scheduling, and what happens when the host is offline
9. Privacy and retention
10. Storage design
11. Storage estimate
12. Migrating and linking existing data

---

## 1. Principles

1. **Append-only.** A retrieval is never edited or replaced. A second retrieval of the same run is a new row with `retrieval_seq = 2` (§10).
2. **Provider ≠ model.** Open-Meteo is the *provider*; `ecmwf_ifs025`, `gfs_seamless` and `icon_seamless` are the *upstream models*; CropCast's EMOS and the shadow models are *CropCast models*. Open-Meteo processes what it serves:
   - downscaling to a 90 m elevation model;
   - a "land" grid cell with similar elevation;
   - stitching each run onto the previous one (S6, V).

   So every value records the request parameters that control that processing.
3. **UTC everywhere.** IST periods are *derived* (IST = UTC + 05:30, no daylight saving) and labelled with an explicit window code (M §3).
4. **Separate pipelines.** Forecasts and observations are separate pipelines and tables. Matching (M) is a third step that only reads them.
5. **Raw first.** The HTTP body is stored compressed with its SHA-256 *before* anything is parsed. A parsing bug can then be fixed and re-run without data loss.
6. **No coordinates of farmers.** Only supported locations and NWP grid cells are archived (§9).

---

## 2. Forecast collection

### 2.1 Jobs and timing

IST = UTC + 5:30. Run availability: a global 00 UTC run is "accessible from approximately 04–06 UTC" on Open-Meteo (S4, V); ECMWF disseminates 00 UTC open data at about 05:45 UTC (S8, V).

| Job **[new]** | IST | UTC | What it archives | Why at this time |
|---|---|---|---|---|
| `archive.issue` | 07:00 | 01:30 | The farmer-facing issue: the Forecast API response exactly as the app uses it (both calls of `nwp_advisory._fetch_uncached`), plus CropCast served and shadow forecasts, plus each model's metadata (`last_run_initialisation_time`, S3) | Keeps the existing morning issue time (`scripts/schedule_daily_update.ps1:12`); the latest available runs are then about 18 UTC of the previous day (Q risk 4) |
| `archive.runs_00z` | 14:30 | 09:00 | Single Runs API, `run=<today>T00:00`, for each model and location (and grid cells, §2.4) | ECMWF's 00 UTC run reached Open-Meteo at 08:07 UTC on 2026-11-04 (its `meta.json`). **Implemented** as `research/archive_raw.py`, which also recovers missing runs of the last 3 days |
| `archive.runs_12z` | 02:30 (next day) | 21:00 | Single Runs API, `run=<today>T12:00` | Same rule, 9 h after initialisation. **Implemented** (same task) |
| `archive.ensembles` | 13:00 | 07:30 | Ensemble API: 00 UTC IFS ENS, AIFS ENS, GEFS and ICON-EPS members at the 3 stations; means and spreads at all 14 locations | Members are kept by the provider for only about 3 days (S5), so they must be archived daily |
| `archive.reconcile` | 13:30 | 08:00 | Checks every expected (model, cycle, location) key from the last 7 days; re-requests missing ones from Single Runs (labelled `backfilled`) | Recovery after outages (§8) |

The 06 and 18 UTC cycles are archived only through the 07:00 issue (when they are the latest run). Archiving all four cycles doubles storage for little verification value (§11), so it is optional.

### 2.2 Requests per model

| Endpoint | Parameters | Notes |
|---|---|---|
| Single Runs `https://single-runs-api.open-meteo.com/v1/forecast` (S4) | `latitude`, `longitude`, `models=<one model>`, `run=YYYY-MM-DDTHH:MM`, `hourly=temperature_2m,precipitation,relative_humidity_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,wind_gusts_10m,surface_pressure,pressure_msl`, `timezone=GMT`, `forecast_days=8` | One model per request, so each response belongs to exactly one initialisation. Keep the default `elevation` and `cell_selection`, which match the training data, and **record them**. |
| Forecast API (as the app calls it) | Exactly the parameters of `backend/nwp_advisory.py:150-151, 157-158` | Stitched across runs (S6), so `init_time_source = "metadata"`: the latest initialisation reported by S3 at retrieval, with the caveat that later days may come from an older run. |
| Model metadata (S3) | One call per model | Free: "Metadata API calls don't count toward request limits" (S3, V). Stores `last_run_initialisation_time`, `last_run_availability_time` and `update_interval_seconds`. |
| Ensemble API (S5) | `models=ecmwf_ifs025_ensemble,...` (exact model IDs to confirm), `hourly=temperature_2m,precipitation` | Stations: all members. Other locations: ensemble mean and spread only. |

### 2.3 CropCast forecasts and shadow models

At `archive.issue`, after the NWP archive is written, CropCast's own forecasts are computed **from the archived NWP response**, not from a separate download. Every CropCast value then points to its exact inputs.

| Model | Served? | Produced from | Compute per issue | Evidence |
|---|---|---|---|---|
| Served (EMOS for the available model subset + station PIT map for Tmax and Tmin) | Yes | `research.served.Served` | 14 locations × 6 leads × 3 variables = 252 rows, negligible | `backend/nwp_advisory.py:550-556` |
| Raw ensemble (3-model quantiles) | No | NWP values | Negligible | `research/evaluate.py:124-126` |
| MOS, LightGBM, QRNN, Transformer | **Shadow** (archived, never shown) | Models from the registry (O §5) | Inference on 252 rows: about 1 s each on CPU (estimate) | Refit times in `research/results/update_log.txt` (below) |

**Training cost, from the log.** On 2026-10-30, the QRNN refits took about 16 s (Tmax) and 9 s (Tmin), and the Transformer for rain about 57 s (`update_log.txt` 16:31:01–16:32:23; 69,252 and 48,240 rows). Daily shadow inference is therefore cheap. Only the monthly candidate training (O §3) and the cross-validated evaluation (about 2.6 h for the full study, `update_log.txt` 00:31–03:08 on 2026-11-04) cost real time.

**Shadow rule.** Shadow forecasts are written with `served = false`. No API endpoint returns them to farmers (N §6 shows them only on the research tab).

### 2.4 The NWP grid cells over Palakkad district

**Box.** `DISTRICT_BOUNDS` (`backend/nwp_advisory.py:491`) spans 1.05° × 1.10°.

**Points per model** (estimate):

- ECMWF and GFS at 0.25°: a 5 × 5 grid, about 25 cells each.
- ICON at about 13 km (S5 gives 13 km for ICON-EPS; the deterministic grid is assumed similar): about 9 × 9 = 81 points.

**Recommendation.** Archive the grid only from the 00 UTC Single Runs job: (25 + 25 + 81) = 131 requests a day. It is worth doing for:

- spatial verification against IMD gridded rain once it is published;
- future area-based products.

Storage and calls are estimated in §11.

### 2.5 Extra forecast sources

| Source | Scientifically useful? | Practical? | Decision |
|---|---|---|---|
| Ensembles (IFS ENS, AIFS ENS, GEFS, ICON-EPS; also Google WeatherNext 2) via the Ensemble API (S5) | Yes: spread is a standard EMOS predictor (`research/emos.py` uses NWP spread across 3 models) | Free (non-commercial); members kept about 3 days, so CropCast must archive them | **Archive now** (`archive.ensembles`); research use after ≥ 1 year (O §3) |
| ECMWF AIFS (data-driven) | Yes, as an extra model (CC BY 4.0, S8) | AIFS ENS via the Ensemble API (S5); deterministic AIFS through Open-Meteo **not checked** | Archive the ensemble; evaluate after a year |
| Direct open data (ECMWF open data, NOAA NOMADS, DWD) | Same models, raw grids without Open-Meteo processing | Needs GRIB decoding; ECMWF CC BY 4.0 (S8); NOAA and DWD terms not checked (U) | **Fallback only**: if Open-Meteo is unavailable for > 24 h, fetch ECMWF and GFS 00 UTC point values from GRIB. Mark them `provider = ecmwf-opendata` / `nomads`; never mix them silently with Open-Meteo values (downscaling differs) |
| IMD model output (IMD GFS, NCMRWF) | Would be useful | No public machine-readable feed found | Not used; revisit if IMD offers one |

---

## 3. What is stored for every forecast value

Mapped to the brief's 19 fields (table definitions in §10):

| # | Field | Column | Source of the value |
|---|---|---|---|
| 1 | Provider and upstream model | `forecast_runs.provider`, `upstream_model` | Request |
| 2 | Model name and version | `forecast_runs.model_name`, `model_version` (registry ID), `code_commit` | Registry; `git rev-parse HEAD` plus a dirty flag |
| 3 | Initialisation time (UTC) | `forecast_runs.init_time_utc`, `init_time_source` | `run=` parameter (exact) or metadata (approximate) |
| 4 | Issue time | `forecast_runs.issue_time_utc` | Metadata `last_run_availability_time` |
| 5 | Valid period and window | `forecast_values.valid_start_utc`, `valid_end_utc`, `accumulation_window` | Hourly time stamp; aggregation code |
| 6 | Lead from initialisation | `forecast_values.lead_hours` = `valid_end_utc − init_time_utc`; also `lead_day_issue` (IST days after the issue date, as the app shows) | Computed |
| 7 | Requested and returned coordinates | `req_lat`, `req_lon`, `cell_lat`, `cell_lon`, `cell_elevation_m` | Response top-level `latitude`, `longitude` = "center of the weather grid-cell", and `elevation` (S6) |
| 8 | Grid-cell ID | `grid_cell_id = "<model>:<cell_lat 4 dp>:<cell_lon 4 dp>"` | Derived |
| 9 | Variable and unit | `variable`, `unit` | Response `hourly_units` |
| 10–13 | Raw value, post-processed value, distribution parameters, quantiles | `value_type` ∈ {raw, postprocessed, distribution}; distribution rows carry `mu`, `sigma`, `quantile_levels_id`, `quantiles_json` | — |
| 14 | Event probabilities | `probabilities_json` (every event in `nwp_advisory.EVENTS`: rain ≥ 2.5, 5, 35.5, 64.5 mm; heat ≥ 35 and 36 °C; dry day) | — |
| 15 | Retrieval time | `forecast_runs.retrieval_time_utc` | Clock (NTP-synced host) |
| 16 | HTTP status and headers | `http_status`, `response_headers_json` (Date, Content-Type, any cache or generation headers) | Response |
| 17 | Request URL and parameters | `request_url`, `request_params_json` | Request |
| 18 | Hash and raw body | `response_sha256`; `raw_payload_path` → `archive/raw/YYYY/MM/DD/<sha256>.json.gz` | Response |
| 19 | Data-quality status | `forecast_runs.status`, `qc_flags` | §7 checks |

---

## 4. Observation collection

A separate job set. Categories are fixed and never merged: `station_direct`, `rain_gauge`, `gridded_observation`, `satellite_estimate`, `reanalysis`, `model_derived`.

| Source | Category | Variables | Frequency and delay | Revisions | Licence | Reliability for Kerala | Decision |
|---|---|---|---|---|---|---|---|
| Ogimet SYNOP, WMO 43335 / 43357 / 43321 (`research/fetch.py:224-253`) | `station_direct` (temperature, humidity, wind, pressure); `rain_gauge` (24 h total group) | Tmax (12 UTC report), Tmin and 24 h rain (03 UTC report), T, Td, wind and pressure at each synoptic hour | Reports arrive within hours; late reports for days (the code re-reads 7 days, `fetch.py:232-233`) | Corrected reports possible. Store **every** report text; a changed text for the same time is a new revision | None found; "don't abuse", not for mission-critical use (S15) | Decoding agrees with NOAA ISD on 99.1–100% of days (`research/results/station_sources.json`) | **Primary truth.** Request permission (Q risk 10) |
| NOAA ISD (`fetch.py:186-200`) | `station_direct`, `rain_gauge` | Same | India feed stopped 2025-08-24 (`research/config.py:27-28`) | — | U | — | Historical only |
| IMD AWS / ARG | `station_direct`, `rain_gauge` | 15-min to hourly | — | — | Public portal locked May 2025; paid Data Supply Portal (S13, U) | About 150 IMD AWS/ARG in Kerala; quality issues reported (U) | Not available; apply for research access |
| KAU and KSDMA stations | `station_direct` | — | KSDMA's 51 new AWS give near-real-time data to institutions (S14, U) | — | — | — | Ask KAU and KSDMA for a research data feed (the biggest possible gain in verification sites) |
| IMD 0.25° gridded rain (`fetch.py:256-268`) | `gridded_observation` | Daily rain to 08:30 IST | Yearly, about a year late | Rare re-releases (U); store the file hash | Not checked | Gauge-based; shares gauges with the stations (`README.md:164-165`) | Keep; it is the rain training target |
| ERA5T then ERA5 (Open-Meteo archive, or CDS) | `reanalysis` | Hourly T, rain, RH, wind, pressure | ERA5T about 5 days behind; final ERA5 about 2–3 months later, overwriting ERA5T (S9) | **Yes**: re-fetch at +3 months and store as revision 2 | CC BY 4.0 (S10) | Temperature close at Palakkad, rain poor (`README.md:161-163`) | Keep for all 14 locations; **fetch hourly** to build the 08:30 rain window (M §3) |
| ERA5-Land | `reanalysis` | Soil moisture, T | Not checked | As ERA5 | CC BY 4.0 | Not investigated | Later, for the water balance |
| NASA POWER (`fetch.py:170-183`) | `model_derived` (MERRA-2 / GEOS-IT, temperature **and rain**) | Daily | About 2 days (GEOS-IT) | MERRA-2 replaces GEOS-IT later | Not checked | The POWER daily API's response header named MERRA-2 (June–August 2026) and GEOS-IT (late October 2026) as the source of PRECTOTCORR at Palakkad, not IMERG (queried 4 November 2026) | **Not used as an observation:** another model analysis; ERA5 already covers reanalysis |
| GPM IMERG Early / Late / Final | `satellite_estimate` | Half-hourly rain, 0.1° | About 4 h / 14 h / 3.5 months (S12) | Early, Late and Final are distinct products; store as `source = imerg_late` etc. | NASA open data (U) | Orographic biases in Kerala likely (not verified here) | **Implemented** (Late, `research/verify/imerg.py`): CMR lists the half-hours, Earthdata cloud OPeNDAP returns the study-area cells; never `rain_gauge` |
| Meteostat | `model_derived` for Palakkad (`README.md:152-153`) | — | — | — | — | Its rain is model output | **Keep excluded** (not re-investigated) |
| Farmer "raining here" reports (`backend/farmer_tools.py`) | Not in the six categories, so stored apart as `citizen_report` | Yes/no rain | Instant | — | — | Unvalidated | Never used in forecast metrics |

**Observation jobs [new]** (IST / UTC):

| Job | IST | UTC | Action |
|---|---|---|---|
| `obs.synop_morning` | 10:00 | 04:30 | Ogimet for the last 8 days; brings the 03 UTC reports (Tmin, rain) |
| `obs.synop_evening` | 19:30 | 14:00 | Ogimet again; brings the 12 UTC report (Tmax) |
| `obs.era5` | 13:00 | 07:30 | Hourly ERA5T for D−8 … D−5; re-fetch at +90 days as revision |
| `obs.power` | 13:15 | 07:45 | NASA POWER D−10 … D−2 |
| `obs.imerg_late` | 14:30 and 02:30 (with the archive task) | 09:00 and 21:00 | IMERG Late for every window of the last 4 days whose 48 half-hours are out; the 02:30 run gets D−1 |
| `obs.imd_gridded` | Monthly, 1st | — | Tries the previous year's file until it is published |

Every report text and every downloaded file is stored raw with its hash. Decoded values carry `decoder_version`, so a decoding fix creates new values that point to the same raw report.

---

## 5. Archive classes: as issued, backfilled, reconstruction

| `archive_class` | Meaning | Used for |
|---|---|---|
| `as_issued` | Retrieved on the issue day by `archive.*`; for CropCast forecasts, produced by the production model at the time | Operational verification (the record of truth) |
| `backfilled` | Raw NWP from Single Runs retrieved **later** for a past initialisation; any CropCast output recomputed with the model version that was in production then | Recovered verification, always reported separately |
| `reconstruction` | Previous Runs data (`research/data/raw/fc_*.csv`, `pairs.csv.gz`): lead-time offsets stitched across runs, retrieved about 7 days after validity (`fetch.py:272`; Q risk 2) | Research training and evaluation only |
| `research_oof` | Out-of-fold research forecasts (`research/data/raw/oof_*.npz`) | Paper tables |

No metric may pool two classes without saying so; the dashboard filters by class (N §4).

---

## 6. Backfill

1. **Raw NWP as issued, from 2026-04-02** (the start of Open-Meteo's Single Runs archive for most models, S4).
   - Size: 14 locations × 3 models × 2 cycles × 216 days ≈ 18,100 requests, about 2 days of the free quota (10,000/day, S2).
   - **First confirm** that the Single Runs API is available on the free tier (Q risk 10).
   - Value: seven months of *as-issued* NWP runs at the stations. A model trained only on data before 2026-04-02 can then be scored on genuinely issued runs ("pseudo-prospective", labelled `backfilled`, O §2).
2. **Observations.** Ogimet from 2025-01-01 is already in `research/data/raw/ogimet_*.csv`; import it as revision 1, with its retrieval time recorded as unknown before the import date.
3. **CropCast forecasts** can't be backfilled as issued: production changed three times on 2026-11-04 alone (Q risk 1). The live log is imported as legacy (§12).

---

## 7. Validation, retries and failure handling

| Check | Rule | On failure |
|---|---|---|
| HTTP | 200 expected. For 429 or 5xx, retry with backoff (4 tries, 4 → 60 s, like `nwp_advisory._get_forecast`, `backend/nwp_advisory.py:131-144`). Timeout 60 s (Single Runs is slower: "dedicated archive storage", S4) | `forecast_runs.status = failed`; reconcile retries later |
| Body | Valid JSON with `hourly.time` and every requested variable; `utc_offset_seconds == 0` for GMT requests | `status = failed`, but the body is still stored |
| Run identity | For Single Runs, the first `hourly.time` equals the run time (to confirm in WP1 tests) | Flag `run_mismatch` |
| Completeness | 24 hourly values for each derived day; otherwise that aggregate is NULL with flag `incomplete_day` | Partial |
| Physical range (Palakkad) | 2 m temperature 10–48 °C; hourly rain 0–150 mm; daily rain 0–500 mm; RH 5–100%; wind 0–150 km/h; pressure 850–1,050 hPa | Flag `implausible`; excluded from metrics |
| Duplicates | Unique key; same SHA-256 for the same key is a no-op; a different hash means `retrieval_seq + 1` | Logged |
| Grid cell | `cell_lat` and `cell_lon` equal the previous run's for that location and model | Flag `grid_cell_changed` → drift alert (O §3) |
| Provider defaults | `elevation` and `cell_selection` as configured | Flag |

**Logging.** Every job writes an `ingestion_runs` row (start, end, host, code commit, counts, failures). A **daily data-quality report** (`data_quality_reports`, rendered to N's status panel) lists:

- the expected keys versus what was received;
- the flags raised;
- the observations still awaiting arrival;
- the missing days.

---

## 8. Hosting, scheduling, and what happens when the host is offline

**Recommendation: an always-on small Linux VM or server as the archive of record.** It runs `systemd` timers (or cron) for the jobs above, and the FastAPI backend over HTTPS, which Web Push needs anyway (`backend/push.py`).

| Option | Cost (public price, as listed) | Pros | Cons |
|---|---|---|---|
| **KAU or college server** | Free if available | Institutional, near the users | Depends on IT support |
| **Hetzner CX23** (2 vCPU, 4 GB, 40 GB disk) | About €5.49/month + €0.50 IPv4 (Aug 2026 comparison, U [S38]) | Cheap and reliable; enough for a SQLite archive (§11) | Outside India (latency is irrelevant for batch jobs) |
| **GitHub Actions** (scheduled workflow) | Free tier | Second, independent collector | Schedules are best-effort and can be delayed; scheduled workflows in public repositories are disabled after 60 days without activity (S37, V). **Redundancy only** |
| Personal PC (current) | — | Exists | Off or asleep (`WakeToRun=False`, Q risk 3); inside OneDrive. **Research only** |

**When the archive host is offline:**

1. Timers catch up on boot (`Persistent=true` in systemd).
2. `archive.issue` can't be recovered as issued once the day has passed. The day is recorded as `missing_as_issued` in the quality report, never filled silently.
3. `archive.reconcile` back-fills the raw runs from Single Runs while Open-Meteo still holds them, labelled `backfilled` (§5).
4. A **second collector** (GitHub Actions at 12:45 IST) archives the 00 UTC raw runs to a separate store. Duplicates are removed by SHA-256 on import.
5. An alert goes out after one missed `archive.issue` (O §3).

**Backups.** Nightly SQLite `.backup` plus the new raw files, copied off the VM (to the research PC by `rsync`, then OneDrive). This keeps OneDrive out of the live write path (Q risk 3).

---

## 9. Privacy and retention

| Data | Rule |
|---|---|
| Forecast archive | Supported `location_id` or NWP `grid_cell_id` only. **Never request coordinates.** A point forecast (`/api/forecast/point`) is not archived (as today, `backend/nwp_advisory.py:632`). |
| Push subscriptions (`backend/push_subs.json`) | Keep the field location only while subscribed; delete on unsubscribe or failure (as today); store the location rounded to 0.01° (about 1 km), enough for a forecast. **[modify]** `backend/push.py:67-71` |
| `backend/site_cache.json` | Expire entries after 30 days. **[modify]** `backend/field_site.py:177-200` |
| `research/data/crop_reports.jsonl`, `loss_reports.jsonl` | Add to `.gitignore` **[modify]**; drop `farmer_name` or make it explicit opt-in |
| Archive retention | Forecasts, observations and verification: indefinitely (rule 14). Raw payloads: indefinitely (small, §11). Ingestion logs: 2 years |

---

## 10. Storage design

### 10.1 What exists

- Files: CSV, CSV.gz, JSON, JSONL, NPZ and pickle.
- MongoDB (optional) holds user accounts only (`backend/auth.py:19, 62-82`).
- There is no forecast database and no schema to migrate.

### 10.2 Options

| | SQLite (WAL mode) | PostgreSQL (± TimescaleDB) | Parquet + DuckDB |
|---|---|---|---|
| Volume (§11: a few GB a year) | Comfortable | Comfortable | Comfortable |
| Concurrent writes | One writer at a time: fine, the jobs are sequential and the web app only reads | Many writers | Batch files; no transactional upserts |
| Unique keys and idempotency | Yes | Yes | Manual |
| Append-only enforcement | Triggers can reject UPDATE and DELETE | Triggers plus role permissions (REVOKE UPDATE) | Write-once files |
| Dashboard queries | Fast with indexes and pre-aggregated `model_performance_daily` | Fast | Fast analytically, but not a serving DB |
| Backup | Copy one file (`.backup`) | `pg_dump` and a service to run | Copy files |
| Operations for one student | None | A server to maintain | None |
| Hosting | Any VM or PC | VM | Any |

**Recommendation:**

- **SQLite (WAL) as the system of record** for runs, daily values, observations, verification, performance, registry and quality.
- **Hourly raw values stay in the compressed raw payloads**, with a nightly **Parquet export** (partitioned by date and model) for research in DuckDB or pandas.
- TimescaleDB adds nothing at this volume.

**Upgrade path:** move to **PostgreSQL** when more than one process must write, for example a second host or app-side writes. The DDL below is kept portable: no SQLite-only types, and timestamps as ISO-8601 UTC text, which converts to `timestamptz`.

### 10.3 Tables (refined from the brief)

```sql
-- every job execution
CREATE TABLE ingestion_runs (
  id INTEGER PRIMARY KEY, job TEXT NOT NULL, host TEXT, code_commit TEXT, code_dirty INTEGER,
  started_utc TEXT NOT NULL, finished_utc TEXT, status TEXT CHECK (status IN ('ok','partial','failed')),
  n_expected INTEGER, n_received INTEGER, n_failed INTEGER, notes TEXT);

-- one HTTP response (NWP), or one CropCast model output for one location and issue
CREATE TABLE forecast_runs (
  id INTEGER PRIMARY KEY,
  provider TEXT NOT NULL,                 -- 'open-meteo', 'ecmwf-opendata', 'nomads', 'cropcast'
  endpoint TEXT NOT NULL,                 -- 'single-runs','forecast','ensemble','previous-runs','internal'
  upstream_model TEXT NOT NULL,           -- 'ecmwf_ifs025' ...; CropCast rows: the NWP subset used, e.g. 'gfs+ecmwf+icon'
  model_name TEXT NOT NULL,               -- NWP: = upstream_model; CropCast: 'served','emos','mos','lgbm','qrnn','transformer','raw_ens'
  model_version TEXT,                     -- registry id (O §5); NULL for NWP unless the provider reports one
  code_commit TEXT,
  location_id TEXT, grid_cell_id TEXT,    -- exactly one of them is set
  init_time_utc TEXT, init_time_source TEXT CHECK (init_time_source IN ('request','metadata','previous_runs_offset','unknown')),
  issue_time_utc TEXT, retrieval_time_utc TEXT NOT NULL, retrieval_seq INTEGER NOT NULL DEFAULT 1,
  archive_class TEXT NOT NULL CHECK (archive_class IN ('as_issued','backfilled','reconstruction','research_oof')),
  served INTEGER NOT NULL DEFAULT 0,      -- 1 only for the production forecast shown to farmers
  input_run_ids TEXT,                     -- CropCast rows: JSON list of the NWP forecast_runs.id used
  request_url TEXT, request_params_json TEXT, http_status INTEGER, response_headers_json TEXT,
  response_sha256 TEXT, raw_payload_path TEXT, status TEXT NOT NULL, qc_flags TEXT,
  ingestion_run_id INTEGER REFERENCES ingestion_runs(id),
  UNIQUE (provider, endpoint, model_name, upstream_model, location_id, grid_cell_id, init_time_utc, archive_class, retrieval_seq));

-- derived values (daily aggregates of NWP, CropCast distributions); hourly NWP values live in the raw payloads and Parquet
CREATE TABLE forecast_values (
  id INTEGER PRIMARY KEY, forecast_run_id INTEGER NOT NULL REFERENCES forecast_runs(id),
  req_lat REAL, req_lon REAL, cell_lat REAL, cell_lon REAL, cell_elevation_m REAL,
  variable TEXT NOT NULL, unit TEXT NOT NULL, accumulation_window TEXT NOT NULL,   -- window codes in M §3
  valid_start_utc TEXT NOT NULL, valid_end_utc TEXT NOT NULL,
  lead_hours REAL NOT NULL, lead_day_issue INTEGER,
  value_type TEXT NOT NULL CHECK (value_type IN ('raw','postprocessed','distribution','member')),
  value REAL,                             -- raw or point value (the median for distributions)
  mu REAL, sigma REAL, quantile_levels_id TEXT, quantiles_json TEXT, probabilities_json TEXT, member INTEGER,
  aggregator_version TEXT NOT NULL, qc_flags TEXT,
  UNIQUE (forecast_run_id, variable, accumulation_window, valid_start_utc, value_type, member));

CREATE TABLE raw_reports (                -- SYNOP texts and downloaded observation files, append-only
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, station_or_grid_id TEXT NOT NULL, report_time_utc TEXT,
  payload_sha256 TEXT NOT NULL, payload_path TEXT, first_seen_utc TEXT NOT NULL, retrieval_time_utc TEXT NOT NULL,
  UNIQUE (source, station_or_grid_id, report_time_utc, payload_sha256));

CREATE TABLE weather_observations (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL,
  source_category TEXT NOT NULL CHECK (source_category IN ('station_direct','rain_gauge','gridded_observation','satellite_estimate','reanalysis','model_derived')),
  station_or_grid_id TEXT NOT NULL, location_id TEXT, lat REAL, lon REAL,
  variable TEXT NOT NULL, unit TEXT NOT NULL, accumulation_window TEXT NOT NULL,
  period_start_utc TEXT NOT NULL, period_end_utc TEXT NOT NULL,
  value REAL, missing INTEGER NOT NULL DEFAULT 0,
  publication_time_utc TEXT, retrieval_time_utc TEXT NOT NULL,
  qc_status TEXT NOT NULL CHECK (qc_status IN ('raw','passed','flagged','failed')), qc_flags TEXT,
  revision INTEGER NOT NULL DEFAULT 1, supersedes_id INTEGER REFERENCES weather_observations(id),
  raw_report_ids TEXT, decoder_version TEXT NOT NULL, source_metadata_json TEXT,
  UNIQUE (source, station_or_grid_id, variable, accumulation_window, period_start_utc, revision, decoder_version));

-- forecast_verification, verification_status_history, model_performance_daily: M §6
-- model_registry, dataset_versions, evaluation_runs, alerts: O §5
CREATE TABLE data_quality_reports (id INTEGER PRIMARY KEY, report_date TEXT UNIQUE, json TEXT NOT NULL, created_utc TEXT NOT NULL);

-- append-only: the same trigger pattern applies to every archive table
CREATE TRIGGER forecast_runs_no_update BEFORE UPDATE ON forecast_runs BEGIN SELECT RAISE(ABORT, 'append-only'); END;
CREATE TRIGGER forecast_runs_no_delete BEFORE DELETE ON forecast_runs BEGIN SELECT RAISE(ABORT, 'append-only'); END;
```

**Status changes.** Columns that must change, such as verification status, go to their own history tables, so archive rows are never updated.

**Indexes for the dashboard:**

- `forecast_values (variable, accumulation_window, valid_start_utc)`
- `forecast_runs (model_name, archive_class, init_time_utc)`
- `weather_observations (location_id, variable, accumulation_window, period_start_utc)`
- `model_performance_daily (model_version, reference_source, variable, lead_day, verification_date)`

---

## 11. Storage estimate

Every number is an estimate with its arithmetic shown.

**Raw NWP payloads (compressed)**

- **Per response:** 9 hourly variables × 192 h (8 days) = 1,728 values. At about 8 bytes each in JSON, plus time stamps (192 × 18 B), that is about 17 KB, and **about 4 KB gzipped** (assuming a 4:1 ratio on numeric JSON).
- **Locations:** 14 locations × 3 models × 2 cycles (Single Runs) = 84 responses, plus 07:00 Forecast API calls (14 × 3 calls) = 42. That is **126 responses ≈ 0.5 MB/day ≈ 0.18 GB/year**.
- **District grid** (§2.4): 131 extra responses a day from the 00 UTC run only, **≈ 0.5 MB/day ≈ 0.19 GB/year**.
- **Ensembles at 3 stations:**
  - per location, per run, per ensemble: 51 members × 2 variables × 120 steps (15 days, 3-hourly) = 12,240 values, ≈ 25 KB gzipped;
  - for 3 stations, 1 run a day and 4 ensembles: ≈ 0.3 MB/day ≈ 0.11 GB/year.
  - Means and spreads for 14 locations are small.

**Database rows** (daily aggregates and distributions, one row per distribution with arrays)

- **NWP aggregates:** 14 × 3 models × 3 runs (00 UTC, 12 UTC, issue) × 7 lead days × 10 aggregates (Tmax and Tmin on the IST-day and SYNOP windows, rain on the IST-day and 08:30 windows, RH and wind at 03 and 12 UTC) = **8,820 rows/day**.
- **CropCast:** 14 locations × 6 leads × 3 variables × (1 served + 5 shadow or raw) = **1,512 rows/day**.
- **Verification:** the same order as the values that have truth. Stations: 3 locations, all models. ERA5: 14 locations. That is ≈ 3,000 rows/day.
- **Total:** ≈ 13,300 rows/day × about 200 bytes with indexes and JSON arrays ≈ **2.7 MB/day ≈ 1.0 GB/year**.

**Total** ≈ 1.5 GB a year, including raw payloads. A 40 GB VM disk lasts more than 10 years. If all four cycles are archived, the NWP parts double.

**Free-quota check (calls a day)**

| Item | Calls |
|---|---|
| Single Runs | 84 + 131 |
| Issue | 42 |
| Ensembles (Open-Meteo counts fractionally by variables and days, S7, so treat as about 4–8 call-equivalents each) | 4 × 17 locations |
| **Total** | ≈ 350–500 a day, well under 10,000 (S2) |

**The bigger consumer is the app's warm-up loop:** about 1,500 calls a day (Q §6, finding 1).

---

## 12. Migrating and linking existing data

| Existing data | What happens | Label |
|---|---|---|
| `research/data/pairs.csv.gz` (81,214 rows) | Not imported as forecasts. Frozen as dataset version `paper_v1` with SHA-256, row count and date range (O §1). Optionally loaded into `forecast_values` with `init_time_source = previous_runs_offset` | `reconstruction` |
| `research/data/raw/fc_*.csv`, `fc0830_*.csv` | Hashed and registered as the reconstruction's raw source | `reconstruction` |
| `backend/live_log.jsonl` | Imported once, read-only, with its hash recorded. Lines with `source = scheduled` (from 2026-11-03) become `as_issued` CropCast runs with `model_version = legacy:<methods>@<trained_through>` and `init_time_source = unknown`. Lines without `source` (1,651, before 2026-11-03) are `legacy_unlabelled` and excluded from metrics by default. Warm-up and test `app` lines are not imported as verification forecasts | `as_issued` (scheduled only) |
| `research/data/raw/ogimet_*.csv`, `stn_*.csv` | Imported into `raw_reports`, then decoded into observations (revision 1, `decoder_version = dataset.py@<commit>`) | — |
| `research/results/*.json`, `paper_tables.md` | Copied to `research/results/frozen/paper_v1/` with hashes, and registered as `evaluation_runs` (O §5) | `research_oof` |
| `research/data/raw/oof_*.npz` | Registered with hashes; they back the paper tables and the power analysis | `research_oof` |
