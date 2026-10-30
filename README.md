# Palakkad Crop-Stage Weather Alerts

Machine-learning post-processing of operational weather forecasts (GFS, ECMWF IFS, ICON) to produce calibrated,
rice-stage-specific weather-hazard probabilities for 12 locations in Palakkad district, Kerala, plus a FastAPI +
React app that serves the forecasts live.

**Research question.** Does ML post-processing of NWP forecasts improve the skill and decision value of
crop-stage hazard alerts (heavy rain, heat, dry days) at lead times of 1–6 days?

An earlier crop-stress-index (CCSI) approach was dropped after audit: the index was a linear formula of the
same weather fed to the models (Tmax, rain, soil moisture, wind), so same-day "classification" reached 98.6%
by re-learning the formula. With a proper year-blocked split, naïve persistence beat every model at every
horizon. This study targets **future observed weather**, not an index computed from the inputs.

## Results

All numbers come from [research/results/metrics.json](research/results/metrics.json), produced by
`python -m research.evaluate`. See the "Analysis & Research" tab in the app for the full tables.

47,148 forecast–observation pairs, 12 locations, 1 January 2025 to 22 October 2026, lead days 1–6, cross-validated in
two-month blocks with a 7-day buffer. CRPS skill (CRPSS) against the 1991–2020 ERA5 daily climatology; higher is better.

| Method | Tmax | Tmin | Rain | Rain vs IMD gauges (2025) |
|---|---|---|---|---|
| Raw three-model ensemble | −1.0% | −66.8% | 12.6% | 9.6% |
| Linear MOS | 23.4% | 13.4% | 11.6% | 9.0% |
| LightGBM quantile | 20.2% | 12.0% | 16.7% | 11.3% |
| Model-token Transformer | 19.5% | 17.7% | 16.4% | 9.9% |
| **Quantile neural network (deployed)** | **23.5%** | **20.8%** | **17.6%** | **15.3%** |

- The QRNN has the lowest CRPS for all three variables. Diebold–Mariano tests show it is significantly better than
  LightGBM and the Transformer for temperature, and than MOS for Tmin and rain. It is level with MOS for Tmax (p = 0.96).
- Hazard warnings are mixed. Post-processing improves heat warnings (Brier skill for heat ≥ 36 °C: raw −0.04, MOS
  0.27, QRNN 0.21) and dry-day warnings, and raises the ROC AUC for rain ≥ 35.5 mm from 0.72 to 0.83. The raw
  ensemble still has the better Brier skill for rare heavy rain (0.19 vs 0.08), because the quantile models cannot
  express probabilities below 5%.
- Against NASA POWER instead of ERA5, the temperature gains disappear. Part of what is learned is ERA5-specific bias.
- Trained on 2025 and tested on 2026, MOS is best for temperature (27.8%, 20.3%) and LightGBM for rain (14.1%).
- Stage-specific scoring is only possible for germination (rain) and grain filling (dry days). The record has no
  heat events in the vegetative or flowering windows, and too few heavy-rain days at maturity.

## Repository layout

| Path | Contents |
|---|---|
| `research/` | Reproducible study: `fetch` → `dataset` → `evaluate` → `figures`, plus `monitor` for live verification |
| `research/data/` | Paired forecast/observation table and ERA5 climatology (tracked); `raw/` downloads are gitignored |
| `research/results/` | `metrics.json` (all scores, CIs, significance tests) |
| `research/figures/` | Paper figures generated from `metrics.json` |
| `backend/` | FastAPI app; `nwp_advisory.py` serves live forecasts; `nwp_models/` holds the trained models |
| `frontend/` | React (Vite) dashboard |
| `data/` | Palakkad locations, rice stage calendar, crop thresholds |
| `docs/specs/` | Study design |

## Reproduce the study

```bash
python -m pip install -r requirements.txt
python -m research.fetch      # ~10 min; Open-Meteo + NASA POWER, no API keys
python -m research.dataset    # builds research/data/pairs.csv.gz and climatology.csv.gz
python -m research.evaluate   # cross-validation, significance tests, trains backend/nwp_models/
python -m research.figures    # research/figures/*.png
python -m research.metrics    # self-check of the scoring functions
```

`research/data/pairs.csv.gz` is committed, so `evaluate` and `figures` run without downloading anything.

## Run the app (CropCast)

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
| This week | Current conditions, six-day strip (rain, temperature, stage risk), advice, hazard chances, forecast ranges; CSV download and WhatsApp share | `/api/forecast/*`, `/api/weather/current/*` |
| District map | Highest chance of a chosen hazard at every location | `/api/forecast/district` |
| Ask the advisor | Typed or spoken questions and leaf photos, answered with cited live data | `/api/ai-agent/query`, `/classify-crop` |
| Leaf check | Rice leaf blast / brown spot / healthy, with the classifier's probabilities; photo, camera or video | `/classify-crop`, `/api/analyze-video` |
| Farm planner | Stage calendar, six-day crop water balance (FAO-56), pest scouting guide, input and cost planner, schemes | `/api/calendar`, `/api/water` |
| Accuracy | Every verification table and chart | `/api/research/results` |
| Help and offline | Saved forecast, how to read the forecast, helpline | local storage |

The interface is available in English, Malayalam, Tamil and Hindi. The last forecast is saved on the device and shown
with its date when there is no connection.

Main endpoints:

- `GET /api/forecast/{location}?season=Mundakan&sowing_date=2026-10-01` and `GET /api/forecast/point?lat=&lon=`: days 1–6, quantiles, hazard probabilities, rice stage, advice
- `GET /api/water?location=&season=&sowing_date=`: crop water use (Kc × ET₀) against forecast rain
- `GET /api/calendar?season=`: rice stage calendar
- `GET /api/locations`, `GET /api/forecast/district`, `GET /api/research/results`, `GET /api/health`
- `POST /classify-crop`, `POST /api/analyze-video`, `POST /api/ai-agent/query`

Every forecast request for a named location is logged to `backend/live_log.jsonl`; `python -m research.monitor`
scores those forecasts against ERA5 once it is available (about 5 days later).

Optional environment variables: `JWT_SECRET`, `MONGO_URI`, `PRICE_API_KEY` (data.gov.in), `CORS_ORIGINS`, and
`VITE_API_URL` for the frontend.

## Data sources

- Archived lead-time forecasts: Open-Meteo Previous Runs API (`gfs_seamless`, `ecmwf_ifs025`, `icon_seamless`)
- Reference: ERA5 via the Open-Meteo archive API; IMD 0.25° gauge-based gridded rainfall (2025) and NASA POWER as independent checks
- Live: Open-Meteo forecast API (forecasts, current conditions, FAO-56 reference evapotranspiration)
- Leaf disease classifier: `wambugu71/crop_leaf_diseases_vit` (rice: leaf blast, brown spot, healthy); captions: BLIP
- Rice stages and thresholds: `data/palakkad_rice_stage_calendar.csv`, `data/palakkad_crop_stress_thresholds.csv`

## Limitations

- About 22 months of multi-model lead-time forecasts; rare events have wide confidence intervals.
- ERA5 is a reanalysis, not station observations. IMD station data would strengthen the verification.
- Hazards are weather-based; no yield or field damage records are used.
- Alathur and Sreekrishnapuram share the same ERA5 and GFS grid cells, so Sreekrishnapuram is excluded; some other
  locations share a single model's grid cell.
- The leaf classifier covers only three rice classes; sheath blight, bacterial blight and other problems are not detected.
- The water balance counts 80% of forecast rain as effective and leaves percolation to the user's soil choice.

## Future extensions

- IMD and KAU station observations as truth, and a longer forecast archive as it accumulates
- ERA5-Land soil moisture as a predictor and target
- Crop outcome records (yield, insurance claims) to measure decision value directly
- More crops (coconut, banana, vegetables) and more districts, sharing one model across regions
- SMS and WhatsApp push alerts when a stage-relevant hazard passes a farmer-chosen threshold
