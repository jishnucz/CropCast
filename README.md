# CropCast

**Calibrated weather forecasts and verified field-work decisions for paddy farmers in Palakkad district, Kerala.**

CropCast turns three free global weather models (GFS, ECMWF IFS and ICON) into calibrated probabilistic forecasts for 12
block-level locations in Palakkad district, plus Thrissur and Coimbatore, which sit at IMD synoptic stations and are used
for verification. A FastAPI and React application serves the forecasts to farmers in English, Malayalam, Tamil and Hindi:
go/wait calls for spraying, top-dressing and sun-drying, heavy-rain alerts, a crop water balance, a fertiliser
calculator and an advisor.

MTech project by Jishnu M, guided by Shanmuga Priya S (Amrita School of Computing, Amrita Vishwa Vidyapeetham,
Coimbatore). The study is written up as a journal manuscript for *Climate Services*
([docs/paper/](docs/paper/)).

**Research question.** With only a few years of archived forecasts and a handful of weather stations, can simple
statistical post-processing give smallholder farmers forecasts and decisions that verify better than the official
district forecast, and does deep learning add anything?

An earlier crop-stress-index (CCSI) approach was dropped after an audit: the index was a linear formula of the same
weather fed to the models, so same-day "classification" reached 98.6% by re-learning the formula, and with a proper
year-blocked split naïve persistence beat every model. This study targets **future observed weather** instead.

## Results

All numbers come from the result files: [served.json](research/results/served.json) (the forecast the app serves),
[paper_tables.md](research/results/paper_tables.md), [metrics.json](research/results/metrics.json) and
[rain_truth.json](research/results/rain_truth.json). The manuscript is [docs/paper/CropCast_manuscript.md](docs/paper/CropCast_manuscript.md).

81,214 forecast–observation pairs, 14 locations, 968 days (1 March 2024 to 28 October 2026), leads 1–6, blocked
cross-validation (two-month blocks, 7-day buffer), a clean 2026 hold-out and a rolling-origin test. Truth: three IMD
synoptic stations (Palakkad, Thrissur, Coimbatore). Baseline: each station's own climatology from NOAA ISD years before 2024.

- **Simple statistics win.** At the stations EMOS matches or beats LightGBM, a quantile neural network and a
  Transformer (CRPS Tmax 1.193 vs 1.197–1.243 °C; rain on the gauges' 08:30 window 4.072 vs 4.114–4.299 mm, out of fold;
  in the 2026 hold-out QRNN and the Transformer are marginally ahead for rain, not significantly); the neural models are
  significantly worse for Tmin (Holm p ≤ 0.003). **The app serves EMOS** for all three variables, with a two-model
  fallback when an NWP model is missing.
- **Rain truth matters.** Trained on IMD gauge-gridded rain instead of ERA5, rain CRPS at the stations drops by
  0.12–0.23 mm (p ≤ 0.002). Rain is served on the IMD 08:30–08:30 IST rain day.
- **Point calibration.** A station PIT map (leave-one-station-out) cuts Tmax CRPS from 1.150 to 0.903 °C and raises
  80% interval coverage from 0.51 to 0.76 (2026 hold-out: 0.854 °C, 0.76); Tmin 0.595 → 0.556. Rain is already reliable
  (dry-day reliability error 0.0009) and the map made it worse, so rain is served uncalibrated.
- **Against station climatology:** CRPSS Tmax +0.08, Tmin +0.18, rain +0.10 (hold-out +0.10 / +0.21 / +0.07). Rain-event
  Brier skill +0.10 to +0.14. **Heat days (≥ 35 °C) are reliable but not better than climatology at Palakkad and
  Thrissur** (BSS −0.22, −0.36; Coimbatore +0.23).
- **Against the official IMD district forecast** (350 KAU bulletins, Palakkad and Thrissur): MAE Tmax 1.40 vs 2.40 °C,
  Tmin 0.80 vs 1.78 °C, rain 6.39 vs 7.40 mm (rain Holm p = 0.003). Heavy rain ≥ 64.5 mm: official detected none of 45
  forecasts (31 station days), CropCast 13% at P ≥ 0.5 (false-alarm ratio 0.14).
- **Decision value (simulation):** higher relative economic value than the official forecast and the raw models for
  spraying, sun-drying and top-dressing at every cost/loss ratio 0.1–0.6.
- **Retraining:** refitting the served model during 2026 made Tmax worse under every schedule tested (quarterly,
  monthly, weekly, seasonal, 365-day sliding; +0.04 to +0.21 °C CRPS, Holm p ≤ 0.001); only the 365-day window helped
  Tmin (−0.029 °C). So refits are candidates that must pass a fixed test before they replace the served model
  ([cadence.json](research/results/runs/cadence.json)).
- **Limits:** a 2.7-year record, three stations, extreme rain amounts underestimated (on ≥ 64.5 mm days the median
  forecast averages 25.8 mm), no farmer study yet.

## Paper

- [docs/paper/CropCast_manuscript.pdf](docs/paper/CropCast_manuscript.pdf): the manuscript (Elsevier `elsarticle` format, for *Climate Services*)
- [docs/paper/CropCast_overleaf.zip](docs/paper/CropCast_overleaf.zip): LaTeX source for Overleaf (New Project > Upload Project);
  the same files, with the highlights, are in [docs/paper/overleaf/](docs/paper/overleaf/)
- [docs/paper/CropCast_manuscript.docx](docs/paper/CropCast_manuscript.docx) and `.md`: the Word version and its source
- [docs/paper/likely_questions_and_answers.md](docs/paper/likely_questions_and_answers.md): answers for examiners and reviewers

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI app: `nwp_advisory.py` serves the forecasts, `decisions.py` the go/wait calls, `verify_api.py` the live record; `nwp_models/` holds the served model and its registry |
| `frontend/` | React (Vite) application |
| `data/` | Knowledge tables the app uses: rice stage calendar, crop thresholds, practices, advice |
| `research/` | The study: `fetch` → `dataset` → `evaluate`, `served`, `rain_truth`, `experiments`, `experiments_cadence` → `paper_tables`, `paper_figures`; `registry.py` (model registry and promotion gate), `reproduce.py`, `freeze.py`; forecasting extensions `experiments_extensions.py`, `csgd.py`, `ensemble.py` |
| `research/verify/` | Live verification: archive database, observation decoding (SYNOP, ERA5, IMERG), matching, scores, drift alerts |
| `research/data/` | Paired forecast/observation table, ERA5 climatology, KAU bulletin forecasts, IMD sub-divisional rainfall; `raw/paper_v1/` frozen out-of-fold forecasts (other `raw/` downloads are gitignored) |
| `research/datasets/paper_v1/`, `research/results/frozen/` | Frozen copies, with SHA-256 manifests, of the data and results behind the paper |
| `research/results/`, `research/figures/` | Every result file and figure the paper and the app cite |
| `docs/paper/` | The manuscript |
| `docs/audit/` | Audits: `00_REVIEW_SUMMARY.md` (start here), the continuous-verification design K–Q, and the scientific audit of 4 November 2026 |
| `docs/field_study/` | Farmer interview guide and the decision-value study design, for the field study that comes next |
| `docs/review/` | The app's texts in four languages, for agronomist and native-speaker review |
| `scripts/` | Windows task registration, the manuscript's Word build, the review export |

## Reproduce the study

```bash
python -m pip install -r requirements.txt
python -m research.fetch      # first run ~15 min, then incremental (only new days); no API keys
python -m research.dataset    # builds research/data/pairs.csv.gz and climatology.csv.gz
python -m research.evaluate   # cross-validation, significance tests, trains backend/nwp_models/ (~3-4 h)
python -m research.experiments  # hazard models: quantile-derived vs direct, deploys the best per hazard
python -m research.rain_truth # ERA5-trained vs IMD-gauge-trained rain models, scored against the station
python -m research.served     # the served forecast: EMOS + station calibration, verified at the stations; a registry candidate
python -m research.experiments_cadence  # retraining schedules on the frozen 2026 hold-out (~8 min)
python -m research.climate_context      # IMD sub-divisional rainfall summary for the study area
python -m research.paper_tables   # research/results/paper_tables.md (all paper tables)
python -m research.paper_figures  # research/figures/paper_fig*.png
python scripts/build_manuscript_docx.py  # docs/paper/CropCast_manuscript.docx
python -m research.figures    # research/figures/*.png
python -m research.metrics    # self-check of the scoring functions
```

`research/data/pairs.csv.gz` is committed, so `evaluate` and `figures` run without downloading anything.

### Reproduce the paper's numbers exactly

The daily update rebuilds the live pairs, so the live tables move away from the paper. The paper's data, out-of-fold forecasts and results are frozen, with SHA-256 hashes, by `python -m research.freeze`; the retraining and climate-context results the paper adds are frozen in `research/results/frozen/paper_v1_supplement/`. The 2026 hold-out is closed at 2026-01-01 to 2026-10-28 (`config.HOLDOUT`); later days are scored only in the live record.
- `python -m research.reproduce paper_v1` checks the hashes, re-runs `research.paper_tables` on the frozen data and compares every number with the frozen `paper_tables.json` (about 40 s; exit code 1 on any difference). The frozen out-of-fold forecasts it needs are in `research/data/raw/paper_v1/` (23 MB, in git).
- With `CROPCAST_DATASET=paper_v1` set, every paper script (`tune`, `evaluate`, `experiments`, `rain_truth`, `served`, `paper_tables`, `paper_figures`) reads the frozen copy and writes only to `research/results/reproduced/paper_v1/`, never to the live results or models.

### Automatic daily update

`python -m research.update` runs every day:
- it logs the day's forecast for every location, archiving the raw model responses it used;
- it archives the day's ECMWF (51 members) and GFS (31 members) ensemble forecasts at every location (`research.ensemble`, below);
- it keeps the day's IMD block-level forecast and adds IMERG Late satellite rain to the verification database;
- it sends the morning alerts;
- it fetches the new days, rebuilds the pairs and verifies the logged live forecasts.

It never changes the model farmers see on its own. When a refit (7+ data days) or a full re-evaluation (`metrics.json` 30+ days old) is due, it says so in the log, and you run `--refit` or `--full` yourself. Both register a candidate in the model registry; only the promotion gate (below) can put it in production. A lock file prevents overlapping runs, and the log is `research/results/update_log.txt`. The backend picks up new models without a restart.

`python -m research.archive_raw` keeps an append-only archive of every 00 and 12 UTC GFS, ECMWF and ICON run as issued, at every location (`archive/raw/`, gitignored; back it up separately). Each run also recovers any run of the last 3 days it missed.

On Windows, register both jobs:
- `powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_update.ps1` registers the daily 07:00 update;
- `scripts\schedule_archive.ps1` registers the archive at 14:30 and 02:30, when each run is complete on Open-Meteo.

Missed runs start when the PC is next on. On Linux:
- `0 7 * * * cd /path/to/repo && .venv/bin/python -m research.update`
- `30 2,14 * * * cd /path/to/repo && .venv/bin/python -m research.archive_raw`

A personal PC is not a reliable archive host (`docs/audit/L_daily_ingestion_architecture.md` §8).

### Live verification and the model registry

**Verification database.** `python -m research.verify` (run by both scheduled jobs; `--fetch-obs` downloads the latest SYNOP first) builds `archive/cropcast.db`, an append-only SQLite database:
- every archived forecast, as issued: model runs from the archive, and the 07:00 issue with the raw inputs it used;
- every IMD SYNOP report and the observations decoded from it, a corrected report being a new revision.

Each forecast is matched only to an observation with the same window. The windows are rain 08:30–08:30 IST, the maximum to 17:30 IST, the minimum to 08:30 IST, and humidity and wind at the report hour. The served IST-day temperatures form a separate approximate class. Until the report arrives, the forecast stays waiting. Two more references are scored apart, never pooled with the stations: ERA5 reanalysis at every location, and IMERG Late satellite rain on the 08:30 window (`research/verify/imerg.py`; needs `EARTHDATA_TOKEN` and, once, the GES DISC data archive approved in Earthdata Login; `python -m research.verify.imerg --check` tests access). Tests: `python -m research.verify.test_verify`.

**The live record.** The Accuracy page shows yesterday's forecasts against yesterday's station reports, and a summary that appears after 30 days and is greyed until 90. Endpoints: `GET /api/verify/status|daily|summary|compare` (`backend/verify_api.py`).

**Model registry.** `backend/nwp_models/production.json` names the version farmers get. The backend serves that version from `backend/nwp_models/registry/<version>/`, only after checking every file's SHA-256, so research runs that write model files cannot change it. Commands:

| Command | What it does |
|---|---|
| `python -m research.registry status` | Show production, versions and recent events |
| `python -m research.registry candidate` | Refit with new station maps; production unchanged |
| `python -m research.registry evaluate <version>` | Run the gate, with criteria from `research/promotion_criteria.yaml` |
| `python -m research.registry promote <version>` | Needs a passed gate, or `--override "reason"`, which is logged |
| `python -m research.registry rollback --reason "..."` | Return to the previous champion |

`research.update --refit` and `research.served` now produce candidates only. Tests: `python -m research.test_registry`.

**Retraining cadence.** `python -m research.experiments_cadence` compares static, quarterly, monthly, weekly, sliding and seasonal EMOS refits on the frozen 2026 hold-out. In `research/results/runs/cadence.json`, every Tmax refit during 2026 was significantly worse at the stations than the model trained to 2025, by +0.04 to +0.21 °C CRPS. For Tmin, only a 365-day sliding window helped (−0.029 °C). So refits are candidates for the gate, never automatic.

### Forecasting extensions

`python -m research.experiments_extensions` (about 13 min) tests two changes on the frozen paper data, scored at the three IMD stations like the served forecast (`research/results/runs/extensions.json`). CRPS differences are in °C or mm, with negative meaning better, and 95% intervals. P-values are Holm-adjusted over all ten comparisons.

| Change | Cross-validated | 2026 hold-out | Used? |
|---|---|---|---|
| Tmax from EMOS fitted on each station's own record | −0.054 [−0.079, −0.031], p < 0.001; better at all three stations | −0.044 [−0.086, −0.004], Holm p 0.24 | yes, in candidates |
| Tmin, the same | −0.045 [−0.065, −0.029], p < 0.001; better at all three stations | −0.017 [−0.045, 0.009]; its 80% range covers 76% (served: 82%) | yes, in candidates |
| Rain, the same | +0.000 [−0.099, 0.116] | +0.026 [−0.147, 0.209] | no |
| Rain from a censored, shifted gamma (`research/csgd.py`) | +0.049 [−0.004, 0.106]; dry-day Brier 0.132 vs 0.125 | −0.012 [−0.074, 0.045]; Brier 0.130 vs 0.121 | no: the censored logistic stays |

The temperature rows compare with the served forecast as deployed, whose station map uses all three stations outside the test block. The paper's leave-one-station-out map, which is what a location without a station gets, gives −0.057 and −0.060.

**More forecast models.** `python -m research.experiments_more_models fetch`, then `python -m research.experiments_more_models` (`research/results/runs/more_models.json`). It adds JMA GSM and GEM (archived since 2024) and ECMWF's AI model AIFS and the UK Met Office global model (since 2025) to station-specific EMOS at the three stations, comparing on identical rows.
- **Daytime high:** with all four, CRPS fell by 0.164 °C in cross-validation and by 0.167 °C in the 2026 hold-out (0.85 → 0.69, p < 0.001). AIFS alone gave −0.112 and −0.122.
- **Rain:** better in every combination (2026: −0.12 to −0.34 mm), not always significant after Holm adjustment.
- **Night low:** no robust gain.
- **Leakage check** (`docs/audit/analysis/aifs_lead_check.py`): AIFS's skill falls with lead time as a real forecast's does.

Not yet in the served forecast: that needs the four models at all 14 locations and a gated candidate. `docs/assessment_2026-11-05.md` puts this and the other findings in context.

`research.served.STATION_EMOS` lists the variables that the Palakkad, Thrissur and Coimbatore locations take from their own station's EMOS, with no station map. The other 11 locations, and any map point, keep the pooled EMOS and the map.

This is a change of method, not a refit. Routine refits (`research.update --refit`, `research.served --deploy`, `research.registry candidate`) keep production's configuration, so the gate's consistency check still means what it says. `python -m research.served --deploy --station-emos` builds a candidate with station EMOS; one was registered on 5 November 2026 as `served-2026-10-29-480f3a85`. On the gate's 90-day check set it moves the station forecasts by 0.49 °C (Tmax) and 0.24 °C (Tmin) on average, and its spread is 1.21 and 1.16 times the champion's. Both exceed the consistency limits (0.10 °C and 0.9–1.1), so the gate will reject it by design. Adopting it is the owner's decision: `python -m research.registry promote served-2026-10-29-480f3a85 --override "reason"`. It is best made once the live replay has 90 station days and shows that the skill holds (`python -m research.registry evaluate served-2026-10-29-480f3a85`).

**Ensemble members** (`research/ensemble.py`). The daily update archives the ECMWF (51 members) and GFS (31 members) ensemble forecasts at every location from the Open-Meteo Ensemble API. Raw responses go to `archive/raw/`. Each member set's mean and spread per day and lead go to `archive/ensemble/features.csv`. Together they add about 0.3 MB a day. The API keeps no archive by lead time, so the record starts on 5 November 2026; ECMWF's TIGGE archive holds past ensembles if a longer record is needed sooner.

| Command | Does |
|---|---|
| `python -m research.ensemble status` | Days archived, and whether training can start |
| `python -m research.ensemble archive` | Fetches today's ensembles now (once a day per location; the daily update does this) |
| `python -m research.ensemble train` | Once 180 days have both ensembles and ERA5, compares EMOS using the ensembles' own spread with the served EMOS (`research/results/runs/ensemble_emos.json`) |
| `python -m research.ensemble self-check`, `python -m research.csgd` | Tests on synthetic data |

## Run the app

```bash
cd backend && python -m uvicorn app:app --port 8000
cd frontend && npm install && npm run dev      # http://localhost:5173
```

If those ports are taken, run the backend on another port and point the frontend at it:
`CORS_ORIGINS=http://127.0.0.1:5180 python -m uvicorn app:app --port 8010` and
`VITE_API_URL=http://127.0.0.1:8010 npx vite --port 5180`.

What the app does, all from live data:

| Page | What it shows | Data |
|---|---|---|
| Home | **What to do**: up to five ranked actions for the field (alerts; the jobs that fit the crop and stage with their best day and the chance that rain spoils them, from the verified cost-loss rule in `backend/decisions.py`; water; pest scouting), the jobs grid, the decisions' track record, Listen, WhatsApp, "Was this useful?" and opt-in morning alerts (Web Push, `backend/push.py`). Then next 24 hours, raining-here reports, measured rain, the week, my field, what to watch for, IMD radar, quick tools (including the free Kisan Call Centre), crop-loss record | `/api/forecast/*`, `/api/weather/*`, `/api/farmer/*`, `/api/research/track-record` |
| This week | What to do, current conditions, six-day strip, field-work days (spraying, fertiliser, harvest and drying), every hazard's chance by day, forecast ranges against the usual for the date; CSV and WhatsApp | `/api/forecast/*`, `/api/weather/current/*` |
| District map | Highest chance of a chosen hazard at every location | `/api/forecast/district` |
| Ask the advisor | Typed or spoken questions in English, Malayalam, Tamil or Hindi. A language model (Gemini, else Claude; keys in `.env`) answers through tools that return only the verified forecast, measured rain, water need and sourced practice cards; answers naming pesticide products or unsourced doses are rejected. Without a key, over the free-tier quota (Gemini free tier: 20 requests a day) or on a rejected answer, the rule-based advisor answers (English and Malayalam; Tamil and Hindi get a note) | `/api/ai-agent/query` (`backend/advisor_llm.py`, `ai_agent.py`, `advisor_guard.py`, `advisor_forecast.py`) |
| Leaf check | Rice leaf blast / brown spot / healthy, with the classifier's probabilities; photo, camera or video | `/classify-crop`, `/api/analyze-video` |
| Farm planner | This week's jobs and good days; **my field** (marked on a satellite map: area from the boundary, soil texture, pH and stones from SoilGrids, slope and low ground, rivers, canals and ponds nearby from OpenStreetMap); crop stages (Kerala and Tamil Nadu season names); water need with seepage from the field's soil; fertiliser in bags from the KAU (Kerala) or TNAU (Coimbatore) dose for the variety's duration; pests; crop guide; diary; schemes | `/api/calendar`, `/api/water`, `/api/farmer/site`, `/api/farmer/fertiliser`, `/api/farmer/guide` |
| Accuracy | Every verification table and chart; the live record once it has 30 days | `/api/research/results`, `/served`, `/paper-tables`, `/rain-truth`, `/live`, `/experiments` |
| Help and offline | Saved forecast, how to read the forecast, helpline | local storage |

The forecast opens without an account (sign-in is optional). The interface is complete in English, Malayalam, Tamil and Hindi (Malayalam, Tamil and Hindi are machine-assisted and await native review: `python scripts/export_texts_for_review.py`); crop-guide cards are in English. The last forecast is saved on the device and shown
with its date when there is no connection.

Main endpoints:

- `GET /api/forecast/{location}?season=Mundakan&sowing_date=2026-10-01&crop=rice&variety_days=120` and `GET /api/forecast/point?lat=&lon=`: days 1–6, quantiles, hazard probabilities, usual values for the date, field-work calls, rice stage, crop advice and dry-spell alerts. Crops: rice, coconut, banana, tapioca, vegetables (advice rules in `data/crop_weather_advice.csv`)
- `GET /api/water?location=&season=&sowing_date=&crop=`: crop water use (Kc × ET₀; FAO-56 Kc for each crop) against forecast rain
- `POST /api/farmer/report-crop`, `GET /api/farmer/crop-reports` (no names or notes), `GET /api/farmer/weather-summary`
- `POST /api/farmer/loss-report` (crop-loss record with model-estimated weather for the 4 days before; stored in `research/data/loss_reports.jsonl`)
- Forecast responses include `disease_risk` (rules in `backend/nwp_advisory.py: DISEASE_RULES`; humid = afternoon RH >= 70%) and Malayalam advice (`advice_ml`, `alerts[].text_ml`)
- `GET /api/weather/hourly?location=` (next 24 h, uncorrected model), `GET /api/farmer/practices?crop=&stage=` (pests and diseases; `data/rice_practices.csv`, `data/crop_practices.csv`), `GET /api/research/rain-truth`
- `GET /api/calendar?season=`: rice stage calendar
- `GET /api/locations`, `GET /api/forecast/district`, `GET /api/research/results`, `GET /api/health`
- `GET /api/locations?detail=true` (with coordinates), `GET /api/farmer/site?lat=&lon=` (soil, terrain, water and rock near a field), `GET /api/farmer/fertiliser`, `GET /api/research/served`, `GET /api/research/track-record`, `POST /api/farmer/feedback`, `GET /api/farmer/push/key`, `POST /api/farmer/push/subscribe|unsubscribe`
- `POST /classify-crop`, `POST /api/analyze-video`, `POST /api/ai-agent/query`

The daily update logs one forecast per location to `backend/live_log.jsonl`. Each line holds:
- the 19 quantiles and hazard chances;
- the raw model values per day;
- the method names, `trained_through` and `refitted_at`;
- the rain window and the log time.

App requests are logged too, with source `app`. The district-map warm-up and the tests are not logged.

`python -m research.monitor` scores the **scheduled** forecasts only:
- against ERA5, about 5 days later;
- against the IMD stations (Ogimet SYNOP), 1–2 days later.

Rain is scored on the 08:30–08:30 window on both sides. The prospective record started on 2026-11-03 (Palakkad), and on 2026-11-04 for Thrissur and Coimbatore.

Settings go in `.env` at the repository root (gitignored; the backend loads it at start, and variables already set in the environment win):

| Variable | Used for |
|---|---|
| `GEMINI_API_KEY` | AI advisor (`backend/advisor_llm.py`); without it the rule-based advisor answers |
| `JWT_SECRET` | Signs sign-in tokens; without it, every backend restart signs everyone out |
| `EARTHDATA_TOKEN` | NASA Earthdata Login user token, for IMERG satellite rain; tokens expire after 60 days |
| `DATA_GOV_API_KEY` | data.gov.in Open Government Data API key |
| `MONGO_URI`, `CORS_ORIGINS` | Optional: user store, allowed frontend origins |

`VITE_API_URL` goes in `frontend/.env` for a frontend served apart from the backend.

## Data sources

- Archived lead-time forecasts: Open-Meteo Previous Runs API (`gfs_seamless`, `ecmwf_ifs025`, `icon_seamless`)
- Reference: ERA5 via the Open-Meteo archive API; IMD 0.25° gauge-based gridded rainfall (imdpune.gov.in, 2024
  onward, published a year after it ends) as an independent check. NASA POWER is a further comparison only: its rain is
  MERRA-2/GEOS-IT model output, not a measurement
- Satellite rain (live record only): NASA GPM IMERG Late, half-hourly, 0.1° (GES DISC collection GPM_3IMERGHHL V07,
  through NASA CMR and Earthdata cloud OPeNDAP), summed over the 08:30–08:30 window and fetched by the daily update
  (`research.verify --fetch-imerg`). A satellite estimate, not a gauge. The district map can overlay NASA GIBS's
  latest half-hourly IMERG image (`IMERG_Precipitation_Rate_30min`; no account needed)
- Station observations: IMD synoptic stations Palakkad (43335), Thrissur (43357) and Coimbatore (43321). FM-12 SYNOP
  from NOAA ISD (`noaa-global-hourly-pds`, to 2025-08-24, where NOAA's India feed stops) and raw SYNOP from Ogimet (WMO
  GTS, 2025 to the present). The two decodings agree on 99–100% of overlapping days (`research/results/station_sources.json`).
- Rain windows: gauges, IMD gridded rain and IMD forecasts are 24 h totals to 08:30 IST. The deployed rain model uses
  NWP rain summed over the same window (`research.fetch.fetch_rain0830`, `config.RAIN_WINDOW`).
- Official forecasts: IMD district forecasts printed in KAU agromet advisory bulletins (`research.fetch_bulletins`). Meteostat was checked and not used: its Palakkad rain is model output
  (`metno_forecast`) and about a third of its temperatures are too, not gauge readings.
- Official block-level forecasts: IMD Meteorological Centre Thiruvananthapuram's five-day forecast for every Kerala block
  (rain, temperature, humidity, wind, cloud), covering 12 CropCast locations. IMD replaces the PDF daily, so the daily
  update keeps each issue (`research.fetch_imd_blocks`: `research/data/imd_block_forecasts.csv`, from the issue of
  4 November 2026). In it, temperature, humidity and wind were the same for every Palakkad block; only rain varied.
- Live: Open-Meteo forecast API (forecasts, current conditions, FAO-56 reference evapotranspiration)
- Leaf disease classifier: `wambugu71/crop_leaf_diseases_vit` (rice: leaf blast, brown spot, healthy); captions: BLIP
- Rice stages and thresholds: `data/palakkad_rice_stage_calendar.csv`, `data/palakkad_crop_stress_thresholds.csv`

## Limitations

- About 32 months (March 2024 onward) of multi-model lead-time forecasts; rare events have wide confidence intervals.
- ERA5 is a reanalysis, not station observations. At the Palakkad gauge ERA5 temperature is close (Tmax r=0.93, bias
  -0.06 °C) but ERA5 daily rain is not (r=0.38, 3.4 mm/day too dry, vs r=0.79 for IMD gridded rain), so rain skill
  measured against ERA5 is skill at predicting ERA5. `research.rain_truth` tests training on IMD gauge data instead.
- Three IMD stations (one inside the district); IMD gridded rain very likely includes these gauges, so gauge checks of
  IMD-trained rain are not fully independent.
- Hazards are weather-based; no yield or field damage records are used.
- Alathur and Sreekrishnapuram share the same ERA5 and GFS grid cells, so Sreekrishnapuram is excluded; some other
  locations share a single model's grid cell.
- The leaf classifier covers only three rice classes; sheath blight, bacterial blight and other problems are not detected.
- The water balance counts 80% of expected rain as effective; seepage for flooded rice comes from the field's SoilGrids
  texture (lower end of Bouman et al. 2007 ranges), an estimate that a field measurement should replace.
- Heat-day chances are reliable but not better than the station climatology at Palakkad and Thrissur.
- The AI advisor on the free Gemini tier answers about 20 questions a day (one model call per question); a paid key is needed for real use.
- Malayalam, Tamil and Hindi texts and the advice cards still need review by KAU / TNAU experts and native speakers.

## Authorship and use of AI

CropCast was built by Jishnu M as an MTech project guided by Shanmuga Priya S. The code, the analyses and drafts of the manuscript were written
with the assistance of Claude (Anthropic), an AI assistant; every result was produced by the code in this repository and
reviewed by the author, and the commits record the assistance (`Co-Authored-By: Claude`). The manuscript declares this
in its "Declaration of generative AI and AI-assisted technologies in the writing process".

## Future extensions

- IMD and KAU station observations as truth, and a longer forecast archive as it accumulates
- EMOS with the ensemble members' own spread, once about 180 days of them are archived (`research.ensemble train`)
- ERA5-Land soil moisture as a predictor and target
- Crop outcome records (yield, insurance claims) to measure decision value directly
- More crops (coconut, banana, vegetables) and more districts, sharing one model across regions
- SMS and WhatsApp push alerts when a stage-relevant hazard passes a farmer-chosen threshold
