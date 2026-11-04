# P. Implementation roadmap: eight work packages in dependency order

Nothing here is implemented. Every change below needs the owner's approval first (see [00_REVIEW_SUMMARY.md](00_REVIEW_SUMMARY.md)). Markings: **[new]** file or function, **[modify]** existing one. Designs referenced: [L](L_daily_ingestion_architecture.md), [M](M_verification_engine.md), [N](N_operational_dashboard.md), [O](O_continuous_learning.md); evidence in [Q](Q_current_state_audit.md); product priorities R1–R8 from [K](K_competitor_benchmark.md#4-prioritised-product-roadmap).

## Contents

- Before WP1: four small safety changes
- WP1 Daily forecast archiving
- WP2 Daily observation ingestion
- WP3 Forecast–observation matching
- WP4 Verification metrics
- WP5 Performance dashboard
- WP6 Drift monitoring
- WP7 Controlled retraining
- WP8 Champion–challenger promotion
- Summary, dependencies and combined product roadmap
- Deployment, storage, monitoring and testing summary

---

## Before WP1: four small safety changes

Recommended, and each needs approval. They are small and time-critical: the next automatic refit is due about **2026-11-11** and the next automatic full re-evaluation about **2026-12-04** (Q risk 1).

| # | Change | Files | Why now |
|---|---|---|---|
| S1 | **Stop automatic deployment.** `research.update` keeps fetching, rebuilding and verifying, but `refit()` and `full()` run only with an explicit `--refit` or `--full` until WP8 exists. Delete the unused `select_rain_method()` | **[modify]** `research/update.py:146-156, 210-217, 114-131` | Prevents the weekly unguarded EMOS refit and the monthly swap to QRNN/Transformer (Q risk 1) |
| S2 | **Freeze `paper_v1`.** Copy `research/results/*.json`, `paper_tables.md` and `research/data/pairs.csv.gz` into `research/results/frozen/paper_v1/` with a SHA-256 manifest, and commit them | **[new]** folder and manifest; no code | The paper's numbers stop drifting (Q risk 5) |
| S3 | **Label non-farmer traffic.** The warm-up loop logs with `log_source="warm"`; `test_api.py` writes to a temporary log and push-subscriptions file | **[modify]** `backend/nwp_advisory.py:698-707` (pass `log_source`); `backend/app.py:313-328`; `backend/test_api.py` (monkeypatch `nwp_advisory.LOG`, `push.SUBS_FILE`) | The live log stays interpretable (Q risk 8) |
| S4 | **The smallest change that stops forecasts being lost:** an append-only raw archiver (below) | **[new]** `scripts/archive_raw.py` | Every day without it is lost as issued (Q risks 2–4) |

### S4 in detail: `scripts/archive_raw.py`

This is described only; nothing is implemented.

**What it does**

- **Scope:** about 60 lines, standard library plus `requests`. It is independent of the app and the research code, and changes nothing that is served.
- **When it runs:** at 14:30 and 02:30 IST, about 9 h after the 00 and 12 UTC runs start, when all three are complete on Open-Meteo. The scheduled 07:00 issue also archives the responses it used. **Implemented on 2026-11-04:** task "CropCast raw archive" (`scripts/schedule_archive.ps1`); later, systemd timers on the always-on host.
- **What it fetches** for each of the 14 locations × 3 models:
  - the Single Runs API for the latest complete run, `run = floor(now_utc − 6 h, 12 h)` in ISO form (S4);
  - at 07:05, also the Forecast API with exactly the parameters in `backend/nwp_advisory.py:150-151, 157-158`;
  - each model's metadata (S3; free of quota).

**How it stores responses**

- **Body:** gzip to `archive/raw/YYYY/MM/DD/<sha256>.json.gz`, opened with `O_CREAT | O_EXCL`, so an existing file is never overwritten. The same hash means the request was already archived.
- **Manifest:** one JSON line per request in `archive/raw/manifest.jsonl`: `retrieved_utc`, URL, parameters, HTTP status, `Date` and `Content-Type` headers, SHA-256, bytes, model, run, location, `script_version`.
- **Safety:** `archive/` is gitignored and copied off the machine nightly. Failures are written to the manifest with their status, never retried silently forever. There is no parsing and no database: WP1 imports these files later.
- **Size:** about 126 responses a day, about 0.5 MB/day gzipped (L §11).

**One-off backfill (after confirming that Single Runs is free).** 2026-04-02 to today: about 18,100 requests over about 2 days (L §6).

**Limit.** On the PC it still loses days when the PC is off. The same file runs unchanged under cron on the always-on host (WP1 deployment).

---

## WP1 Daily forecast archiving

**Delivers:** L §2–3, §10–12. **Product:** R1, R3.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/archive/__init__.py` · `openmeteo.py`: `single_run(model, run, lat, lon)`, `forecast_as_served(lat, lon)`, `metadata(model)`, `ensemble(models, lat, lon)` · `store.py`: `put_raw(body) → sha256, path`, append-only manifest · `db.py`: connect (WAL), apply migrations, append-only triggers · `cropcast.py`: `issue(loc, nwp_runs)` computes served and shadow forecasts **from the archived NWP responses** (uses `research.served.Served` and registry artifacts) · `jobs.py`: CLI `python -m research.archive issue \| runs00 \| runs12 \| ensembles \| reconcile \| import-raw \| import-legacy` · `migrations/001_init.sql` |
| | **[modify]** `backend/nwp_advisory.py:147-164`: move the two request parameter sets into one function `forecast_params(lat, lon)` used by both the app and `archive.forecast_as_served`, so they can't diverge. Behaviour unchanged |
| **Schema** | Migration 001: `ingestion_runs`, `forecast_runs`, `forecast_values`, `data_quality_reports`, triggers (L §10.3). Import of `archive/raw/manifest.jsonl` (S4) and of the legacy `backend/live_log.jsonl` (L §12) |
| **API** | None public yet (status endpoint in WP5) |
| **Providers** | Open-Meteo Single Runs, Forecast, Metadata and Ensemble APIs. CC BY 4.0; free tier non-commercial < 10,000 calls/day, 5,000/h, 600/min (S2). **Single Runs pricing to confirm** (S4). Expected use about 350–500 calls/day (L §11) |
| **Jobs** | `archive.issue` 07:00 IST (01:30 UTC); `runs00` 14:30 IST (09:00 UTC); `runs12` 02:30 IST (21:00 UTC); `ensembles` 13:00 IST (07:30 UTC); `reconcile` 13:30 IST (08:00 UTC). The timings follow run availability (S4, S8) |
| **Frontend** | None |
| **Evaluation scripts** | None |
| **Deployment** | Always-on Linux host: 2 vCPU, 4 GB RAM, 40 GB disk; Ubuntu LTS; Python venv from `requirements.txt`; NTP; systemd timers with `Persistent=true`. Options and costs in L §8: an institutional server (free if available) or a Hetzner CX23 at about €5.49 + €0.50/month (U [S38]). Secondary collector: GitHub Actions at 12:45 IST (best-effort, S37) |
| **Storage** | Raw about 0.37 GB/year (locations + district grid) + ensembles about 0.11 GB/year + DB about 0.4 GB/year for this package (L §11) |
| **Monitoring** | An `ingestion_runs` row per job; the expected-key check in `reconcile`; an alert when `archive.issue` is missed (WP6 channel; until then a daily e-mail from the job) |
| **Tests** | **Idempotency:** re-running a job adds no rows; the same SHA-256 is a no-op; a different body gives `retrieval_seq = 2`. **Append-only:** UPDATE and DELETE on archive tables raise. **Parameter parity:** the archive request equals the app's request. **Run identity:** the first `hourly.time` equals `run`. **Time zone:** `utc_offset_seconds == 0`. **Classes:** backfill rows are `backfilled`, never `as_issued`. **Privacy:** no point-forecast coordinates are written. **Atomicity:** a crash mid-job leaves no partial run |
| **Complexity** | **M.** About 600–900 lines, mostly I/O; the risks are in provider details, not algorithms |
| **Depends on** | Host decision; Single Runs free-tier confirmation |
| **Risks** | Provider API changes; Single Runs not free; rate limits during backfill (throttle to < 600/min) |

---

## WP2 Daily observation ingestion

**Delivers:** L §4, M §5. **Product:** R1, R8.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/observe/__init__.py` · `synop.py`: Ogimet fetch that stores **every** report text in `raw_reports` before decoding; decoding reuses `research/dataset.py` `_synop()`, `station_obs()` and `_isd_temp()` (imported, not copied), so the paper path stays identical · `era5.py`: **hourly** ERA5 from the Open-Meteo archive (`timezone=GMT`), re-fetched at +90 days as revision 2 (S9) · `power.py` · `imerg.py` (Late run; NASA Earthdata login, free; access method to confirm) · `imd.py` (yearly) · `qc.py` (M §5 rules) · `jobs.py` (`python -m research.observe synop \| era5 \| power \| imerg \| imd`) · `migrations/002_obs.sql` |
| **Schema** | Migration 002: `raw_reports`, `weather_observations` (category enum; revision and `supersedes_id`) and triggers. One-off import of `research/data/raw/ogimet_*.csv` and `stn_*.csv` as revision 1 |
| **API** | None public |
| **Providers** | Ogimet: no licence found; light use (monthly requests, 20 s sleep, as `research/fetch.py:237-247`); **ask permission** (S15). Open-Meteo archive: CC BY 4.0. NASA POWER: licence to confirm. GPM IMERG: NASA open data, needs an Earthdata account. IMD gridded: yearly |
| **Jobs** | `obs.synop_morning` 10:00 IST (04:30 UTC); `obs.synop_evening` 19:30 IST (14:00 UTC); `obs.era5` 13:00 IST; `obs.power` 13:15 IST; `obs.imerg_late` 14:00 IST; `obs.imd_gridded` monthly. Details in L §4 |
| **Frontend** | None |
| **Deployment** | Same host as WP1 |
| **Storage** | Small: 3 stations × 8 reports/day × about 100 B; ERA5 hourly for 14 locations about 50 KB/day |
| **Monitoring** | Pending-observation counts per source; a missing 03 or 12 UTC report for 3 days gives amber (WP6) |
| **Tests** | **Decoder regression:** every case in `research/dataset.py` `synop_check()` and `self_check()`, plus ISD–Ogimet agreement ≥ 0.99 on the overlap (`research/results/station_sources.json`). **Revisions:** a changed report text for the same time gives revision 2 and keeps revision 1. **Categories:** ERA5 can't be inserted as `station_direct`. **QC rules:** each rule on synthetic values. **Idempotency.** **Windows:** the 03 UTC report's 24 h rain is labelled D−1 (`RAIN_0830`) |
| **Complexity** | **M.** The decoders exist; the new parts are revisions, hourly ERA5 and IMERG access |
| **Depends on** | WP1 (`db.py`); Ogimet permission; an Earthdata account |
| **Risks** | Ogimet availability or terms; SYNOP edge cases; IMERG access setup |

---

## WP3 Forecast–observation matching

**Delivers:** M §2–6.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/verify/windows.py`: window codes and their aggregation from hourly values (M §3.1); extends the logic of `research/fetch.py:107-114` · `units.py` (M §4) · `match.py`: eligibility and cut-off (M §2), the exact join on (location, variable, window, valid bounds, unit), `match_class` · `status.py`: the transition table (M §6.2) · `migrations/003_verify.sql` |
| **Schema** | Migration 003: `forecast_verification`, `verification_status_history` (M §6.1) |
| **API** | None public |
| **Jobs** | `verify.match` 20:00 IST (14:30 UTC) daily, after the evening SYNOP; re-run on every new observation revision |
| **Tests** | **M-T1 to M-T7** (M §10): window arithmetic, leads from initialisation, refusal of mismatched windows, units, the status machine (no record without an observation is ever scored; deadline → `rejected (no_observation)`), revisions, time zones |
| **Complexity** | **M.** Logic-dense and correctness-critical; small code |
| **Depends on** | WP1, WP2 |
| **Risks** | The temperature window definition at 12 UTC (open question, M §3.1). Mitigation: compute both and report agreement |

---

## WP4 Verification metrics

**Delivers:** M §7–9, the statistics behind N §5.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/verify/metrics_ops.py`: reuses `research/metrics.py` (`qs_crps`, `diebold_mariano`, `block_bootstrap_ci`, `bss_ci`) without changing it. Adds 99-quantile CRPS from stored μ, σ and the artifact's PIT map (as `served.json`), PIT, coverage, POD, FAR, CSI, frequency bias and reliability bins · `aggregate.py`: nightly `model_performance_daily` · `compare.py`: paired comparison with Holm (reuse `research/paper_tables.py` `holm()`) and `days_needed()` (formula in Q risk 9) · `migrations/004_perf.sql` |
| **Schema** | Migration 004: `model_performance_daily` (M §7.2), `evaluation_runs` |
| **Jobs** | `verify.aggregate` 21:00 IST (15:30 UTC) nightly |
| **Evaluation scripts** | `python -m research.verify report --from --to` writes a markdown report of the period (used by WP8) |
| **Tests** | **M-T8 regression:** from frozen `paper_v1` out-of-fold arrays, `metrics_ops` reproduces `served.json` station CRPS (99 levels) and `paper_tables.md` Table 1 CRPS (19 levels) within 1e-6. **Comparison:** `compare` equals `metrics.diebold_mariano` on synthetic series. **Holm:** equals `paper_tables.holm`. **Sample rules:** thresholds in N §5 |
| **Complexity** | **S–M.** The functions exist; aggregation and indexing are new |
| **Depends on** | WP3 |
| **Risks** | Mixing 19- and 99-level CRPS. Mitigation: `crps_levels` is stored and checked (M §7.1) |

---

## WP5 Performance dashboard

**Delivers:** N. **Product:** R1.

| Item | Detail |
|---|---|
| **Files** | **[new]** `backend/verify_api.py` (endpoints in N §6, reading SQLite read-only). **[modify]** `backend/app.py`: mount the router; keep `/api/research/live` as an alias. **[new]** Frontend: `LiveRecord.jsx`, `YesterdayCards.jsx`, `SeriesChart.jsx`, `ErrorBars.jsx`, `CompareTable.jsx`, `RainPanel.jsx`, `ReliabilityPanel.jsx`, `CoveragePanel.jsx`, `LeadChart.jsx`, `SeasonBars.jsx`, `ExtremesTable.jsx`, `DecisionRecord.jsx`, `PipelineStatus.jsx`. **[modify]** `AnalysisResearch.jsx` (tab and two labels), `PlainAccuracy.jsx` (live line), `DistrictMap.jsx` (metric overlay), `i18n.js`, `i18n_more.js`, `i18n_tahi.js` (four languages) |
| **API** | N §6: `GET /api/verify/status`, `/daily`, `/series`, `/summary`, `/compare`, `/reliability`, `/extremes`, `/decisions`. Every response carries `meta` |
| **Deployment** | HTTPS (also needed by Web Push): nginx with Let's Encrypt on the WP1 host; production frontend build |
| **Tests** | **API contract:** `meta` present, `sample_rule` correct at the boundary values (29, 30, 89, 90 days; 19 and 20 events). **No mixing:** a summary without a reference groups by reference and never pools. **Frontend harness:** the existing page checks plus the live tab at phone width with no overflow and no console errors (the prior harness has 35 checks). **Language keys:** present in all four languages |
| **Complexity** | **M.** Many small components on existing chart code |
| **Depends on** | WP4; HTTPS host |
| **Risks** | Showing early numbers too strongly. Mitigation: the N §5 rules are enforced in the API, not only in the UI |

---

## WP6 Drift monitoring

**Delivers:** O §6.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/verify/drift.py`: CUSUM, EWMA, input-distribution checks, provider-change checks, seasonal skill against the research record (`served.json` `by_season`) · `migrations/005_alerts.sql` · `docs/operations/runbook.md`. **[modify]** `backend/push.py`: `send_owner(text)` to the owner's own subscription, with e-mail as fallback |
| **Schema** | Migration 005: `alerts` (id, kind, level, subject, detail_json, raised_utc, acknowledged_utc, action) |
| **Jobs** | `verify.drift` 21:30 IST nightly; weekly summary Monday 08:00 IST |
| **Monitoring** | This package is the monitoring. **Cross-check:** the GitHub Actions secondary collector also reads `/api/verify/status` daily and opens an issue if the host's last issue is older than 26 h (a dead-man's switch) |
| **Tests** | CUSUM flags a synthetic +1 °C shift within the expected number of days. Replaying 2024–2026 research forecasts as a pseudo-live stream gives ≤ 1 false red alert per season and variable (this calibrates the thresholds). A changed grid cell gives amber |
| **Complexity** | **M** |
| **Depends on** | WP4; at least 60 days of live data before red alerts mean anything (until then thresholds come from the replay) |
| **Risks** | Alert fatigue. Mitigation: replay-calibrated thresholds and acknowledged alerts |

---

## WP7 Controlled retraining

**Delivers:** O §1–3. **Product:** R2. The freeze (S2) can start immediately.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/datasets.py`: `freeze(id)`, `verify(id)`, `build_training_set(definition) → id` with manifests (O §1) · `research/datasets/paper_v1/manifest.json` · `research/experiments_cadence.py`: the O §3.3 experiment (EMOS arms on the closed 2026 hold-out) |
| | **[modify]** `research/evaluate.py`: `--dataset`, `--out`; closed hold-out `2026-01-01..2026-10-28` (today open-ended at `evaluate.py:394`); **remove step 4's deployment** (`evaluate.py:412-430`) into `registry train` · `research/served.py`: same, and `deploy()` becomes candidate registration (`served.py:375-398`) · `research/rain_truth.py:81-82`, `experiments.py:223-238`, `paper_tables.py`: `--dataset`, no writes to `backend/nwp_models/` · `research/update.py` `refit()` and `full()`: produce candidates and run evaluations; never deploy |
| **Schema** | `dataset_versions` (id, kind, manifest_sha256, created_utc, definition_json) in migration 006 (shared with WP8) |
| **Evaluation scripts** | `python -m research.experiments_cadence` writes `research/results/runs/<id>/cadence.json` |
| **Tests** | **Leakage:** train and test (location, date) sets are disjoint with ≥ 7-day buffer; features take `as_of`; the PIT map used in an evaluation is fitted only on PITs before the test period. **Regression:** from `paper_v1`, the scripts reproduce the published numbers (fast: paper tables and served scores from the frozen out-of-fold arrays in seconds; slow, weekly: a full re-run with Tmax EMOS station CRPS 1.193, served Tmax 0.903 and official-comparison MAEs 1.40 vs 2.40 within 1e-3). **No side effects:** running any research script leaves `backend/nwp_models/` byte-identical |
| **Complexity** | **M–L.** It touches the code that produces the paper; the regression tests must be written first |
| **Depends on** | Nothing for the freeze; WP8 registry schema for candidate registration |
| **Risks** | Changing a published number by accident. Mitigation: tests before edits; `paper_v1` immutable |

---

## WP8 Champion–challenger promotion

**Delivers:** O §4–5. **Product:** R2.

| Item | Detail |
|---|---|
| **Files** | **[new]** `research/registry.py`: `train`, `evaluate` (Gate A or B with `promotion_criteria.yaml`), `promote`, `rollback`, `status` · `research/promotion_criteria.yaml` (O §4.3; reviewed values) · `backend/nwp_models/production.json` · `backend/nwp_models/registry/<version>/manifest.json` · `backend/nwp_models/promotion_log.jsonl` |
| | **[modify]** `backend/nwp_advisory.py` `_load()` (`nwp_advisory.py:53-97`): load only the version in `production.json` after checking every SHA-256; on failure keep the loaded model and alert; ignore `meta.json` written by research scripts |
| **Schema** | Migration 006: `model_registry` (O §5.1), `promotion_log`, `dataset_versions` |
| **API** | `GET /api/verify/status` adds `production: {version, promoted_utc, criteria_version}`. Promotion is CLI-only, never an HTTP endpoint |
| **Jobs** | Quarterly candidate training (first Sunday of January, April, July and October, 03:00 IST), or seasonally (May, September) if O §3.3 favours it. `registry evaluate` runs right after training. **No scheduled promotion** |
| **Tests** | **Gate:** a challenger can't reach production without passing the gate (`promote` refuses `candidate` and `rejected`; writing a pickle or `meta.json` into `backend/nwp_models/` doesn't change the served model; an unregistered artifact is never loaded). **Rollback:** round-trip gives forecasts identical to the old version on a fixed input. **Criteria first:** the gate refuses criteria committed after the candidate's training started. **Tampering:** a hash mismatch keeps the old model and raises an alert. **Protected cells:** a synthetic challenger better overall but worse in heavy rain is rejected |
| **Complexity** | **M** |
| **Depends on** | WP7 (candidates), WP4 (metrics), WP3 (as-issued data for Gate B). Gate A on `paper_v1` can run before live data exists |
| **Risks** | The owner's time for reviews. Mitigation: quarterly cadence; a one-page gate report |

---

## Summary, dependencies and combined product roadmap

```
S1–S4 (now) ─┬─▶ WP1 ─▶ WP2 ─▶ WP3 ─▶ WP4 ─┬─▶ WP5 ─▶ (R6 SMS/IVR partnership, R5 NDVI pilot)
             │                              ├─▶ WP6
             └─▶ WP7 (freeze immediately) ──┴─▶ WP8
WP1 ensembles job ─▶ (≥ 1 year of archive) ─▶ R3 ensemble-EMOS research
Field marking (exists) + CDSE ─▶ R4 Sentinel-1 rice-stage research          R7 disease-rule validation (needs KAU data)
```

| Package | Complexity | Main dependency | Product items |
|---|---|---|---|
| S1–S4 | S (a few lines each; S4 about 60 lines) | Approval | R1 |
| WP1 | M | Host; Single Runs terms | R1, R3 |
| WP2 | M | WP1; Ogimet permission | R1, R8 |
| WP3 | M | WP1, WP2 | R1 |
| WP4 | S–M | WP3 | R1 |
| WP5 | M | WP4; HTTPS | R1 |
| WP6 | M | WP4 | R1, R2 |
| WP7 | M–L | — (freeze); WP8 | R2 |
| WP8 | M | WP7, WP4 | R2 |

**Start first: S1–S4, then WP1.** S1 and S2 protect what already exists. S4 starts the as-issued record today. WP1 makes that record a proper archive. **WP7's freeze runs in parallel**, because it depends on nothing.

**Product items after WP5:**

| Item | Why it waits |
|---|---|
| R6 (SMS or IVR with KAU, KVK or mKisan) | Its argument is the live track record |
| R5 (NDVI pilot outside the monsoon) | — |
| R4 and R7 | Research projects |
| R3 (ensemble EMOS) | Starts collecting in WP1 and waits about a year for data |

---

## Deployment, storage, monitoring and testing summary

- **Host.** An always-on Linux VM or institutional server: 2 vCPU, 4 GB, 40 GB, Ubuntu LTS, Python venv, systemd timers, nginx with HTTPS, NTP. About €6/month as listed (U [S38]), or free on a KAU or college server. The personal PC remains the research workstation and receives nightly copies.
- **Secrets.** `.env` (Gemini key) stays out of git (`.gitignore`). The archive needs no keys; Earthdata credentials for IMERG go in `.env`.
- **Storage.** About 1.5 GB/year in total, raw payloads included; a 40 GB disk lasts more than 10 years (L §11). Nightly SQLite `.backup` plus new raw files copied off the host.
- **Monitoring.**
  - `ingestion_runs`;
  - the daily quality report;
  - the dashboard status strip;
  - owner alerts by Web Push and e-mail (WP6);
  - an external dead-man's switch from the secondary collector.
- **Testing requirements:**

| Kind | Packages |
|---|---|
| Unit tests: windows, time zones, units, leads, status machine, QC | WP2, WP3 |
| Ingestion idempotency and append-only enforcement | WP1, WP2 |
| Leakage tests | WP7 |
| Regression tests reproducing the published numbers from `paper_v1` | WP4, WP7 |
| Gate tests proving a challenger can't reach production without passing | WP8 |
| API contract and sample-rule tests | WP5 |
| Drift replay calibration | WP6 |

  All tests use temporary databases and files, never `backend/live_log.jsonl`, `push_subs.json` or `backend/nwp_models/` (Q §6, finding 2).
