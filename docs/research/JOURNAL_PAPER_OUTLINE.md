# Paper outline

Numbers belong in the paper only from the result files of the final run (`research/results/paper_tables.md`,
`metrics.json`, `experiments.json`, `rain_truth.json`, `live_verification.json`); do not copy figures from older drafts.

## Working title

Which truth to learn from? Post-processing multi-model forecasts for agricultural weather hazards in Kerala, verified
against reanalysis, gauge-gridded rain and a synoptic station

## Candidate journals

Meteorological Applications (RMetS) fits applied post-processing with a user focus; Agricultural and Forest
Meteorology fits the crop-hazard angle; Weather and Forecasting fits the verification argument. Check each journal's
current scope and fees before choosing.

## Claim the paper makes

1. ML post-processing of GFS / ECMWF IFS / ICON lead-1–6 forecasts adds skill over the raw multi-model ensemble, over
   climatology and over the standard EMOS benchmark, verified at three IMD synoptic stations in three climates (Kerala
   midland, the Palakkad Gap, the Tamil Nadu rain shadow) and in a clean forward-in-time hold-out (2026).
2. For rainfall, the choice of training truth changes the conclusions. ERA5 rain is a poor proxy for gauge rain here
   (r = 0.38 at Palakkad). Models trained on IMD gauge-gridded rain beat ERA5-trained ones at the gauges; selecting the
   rain model by its ERA5 score picks a worse model.
3. Against the forecast farmers actually receive (IMD's district forecast in the KAU agromet bulletins), the
   post-processed forecast is [better / not better: fill from paper_tables.md] for temperature and rain events.
4. Hazard probabilities and their honest uncertainty: direct event models for rain hazards, block-bootstrap confidence
   intervals on every Brier skill score, and point-scale recalibration so that stated ranges hold at a farm.

Each claim must be checked against the regenerated results before writing; claim 3 in particular may come out either way.

## Sections

1. **Introduction.** Agromet advisories in Kerala (IMD / KAU agromet bulletins, Gramin Krishi Mausam Sewa); the need for
   calibrated, crop-stage probabilities; post-processing literature (EMOS: Gneiting et al. 2005; censored logistic:
   Messner et al. 2014; quantile regression forests / QRNN; neural and transformer post-processors); reanalysis-as-truth
   practice and its known weakness for tropical convective rain.
2. **Data.**
   - 14 locations: 12 in Palakkad district plus Thrissur and Coimbatore, each of the last two at an IMD station.
   - NWP: Open-Meteo previous-runs archive, leads 1–6, from 2024-03 (all three models available).
   - Truth: ERA5 (1991–2020 climatology and training targets for temperature); IMD 0.25° gauge-gridded rain (2024–2025);
     IMD synoptic stations 43335 Palakkad, 43357 Thrissur, 43321 Coimbatore.
   - Station decoding: NOAA ISD FM-12 to 2025-08-24, then raw SYNOP from Ogimet (WMO GTS) to the present. Tmax from
     the 12 UTC section-3 group 1, Tmin from the 03 UTC group 2, 24 h rain at 03 UTC (group 6RRR/, which IMD sends with
     tR = "/") assigned to the previous day; iR = 3 means 0 mm. On the 2025 overlap the two archives agree on
     98–100 % of days for every variable at every station (research/results/station_sources.json).
   - Official forecasts: 350 KAU agromet bulletins (Palakkad 208, Thrissur 142, Aug 2024 – Oct 2026), 5-day IMD
     district forecasts of rain, Tmax and Tmin, parsed from both bulletin layouts. Early-2024 bulletins with the table
     as an image are excluded.
   - State why Meteostat was rejected (model-filled Palakkad rain). NASA POWER as a secondary reference.
3. **Methods.**
   - Benchmarks: raw models, raw ensemble, climatology, linear MOS, EMOS (NGR for temperature, censored logistic on
     √rain), all per lead day.
   - ML: LightGBM quantile regression, QRNN, model-token Transformer (19 quantiles).
   - Direct event models: logistic, LightGBM classifier; quantile-derived hazard probabilities as alternatives. The
     deployed hazard model is the cross-validated winner and is served exactly as verified.
   - Validation: blocked CV (two-month blocks, 7-day buffer); clean chronological hold-out (train to 2025, test 2026)
     scored against ERA5 and the stations; LightGBM tuning used 2025 data (so its CV row is slightly optimistic; noted).
   - Scores: CRPS, CRPSS, MAE, bias, 90 % interval coverage; Brier skill with block-bootstrap 95 % CI, ROC AUC,
     reliability, relative economic value; Diebold–Mariano with block bootstrap on daily mean differences.
   - Official-forecast comparison: same location, valid date and lead; deterministic bulletin scored by MAE (= CRPS);
     ours by median MAE and CRPS; rain events (≥2.5, ≥35.5, ≥64.5 mm) by hit rate, false alarm ratio, Peirce skill.
   - Point-scale recalibration: shift/scale of the median and a spread factor, fitted leave-one-station-out.
   - Prospective verification: one logged forecast per location per day from 2026-11-03 (scheduled), scored against
     ERA5 and the stations as observations arrive.
4. **Results** (all numbers from research/results/paper_tables.md and the JSON files of the final run).
   - 4.1 Station verification, all three stations, CV (per station and pooled), including EMOS.
   - 4.2 Clean 2026 hold-out against the stations.
   - 4.3 Rain truth experiment (IMD- vs ERA5-trained).
   - 4.4 Official IMD district forecast vs ours vs raw, by lead day; rain-event contingency scores.
   - 4.5 Hazards with BSS confidence intervals (station, IMD gridded, ERA5); reliability; economic value.
   - 4.6 Point-scale recalibration: coverage before and after at each held-out station.
   - 4.7 Prospective verification so far (report the number of days; it is short).
5. **Discussion.** ERA5 rain vs gauges in the Western Ghats lee; what beating (or not) the official forecast means for
   agromet services; the one-year lag of IMD gridded rain; representativeness of a point gauge. Limitations: 32 months,
   three stations, few very heavy rain days (report event counts with every hazard result), no field outcomes.
6. **Conclusion.**

## Figures to make (from the result files)

1. Map: locations, grid cells, the three stations.
2. CRPSS by method and variable against ERA5, IMD and stations.
3. Rain-truth matrix: CRPS of ERA5- vs IMD-trained models against each reference.
4. ERA5 vs station vs IMD daily rain scatter at Palakkad.
5. MAE by lead day: official bulletin vs ours vs raw, per station.
6. Reliability diagrams for heavy rain, heat ≥ 35 °C and dry day, with event counts.
7. Coverage before/after point recalibration.

## Still needed before submission

- Run the full re-evaluation with the three stations and regenerate every number (python -m research.update --full).
- Ablation (single NWP model; no static features; no climatology feature).
- More stations: KAU RARS Pattambi and Vellanikkara observatories (letter from the guide to KAU); IMD AWS/ARG data
  by academic request.
- Let the prospective record run through the northeast monsoon (to January) before reporting it.
- Archive code and data with a DOI (Zenodo) and add a data-availability statement.
