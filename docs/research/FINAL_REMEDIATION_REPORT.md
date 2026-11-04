# CropCast: scientific remediation report

Last updated 2026-11-03. Every number here is read from `research/results/metrics.json`, `experiments.json` or
`rain_truth.json`; rerun `python -m research.update --full` to regenerate them. This replaces the 2026-10-30 version,
which contained figures that were not taken from result files and a rare-event conclusion that did not survive more data.

## 1. Corrections to the earlier version

| Earlier claim | Status | What the results show |
|---|---|---|
| "Heavy-rain BSS improved +1425% by deploying the raw ensemble" | Withdrawn | On 32 months of data the best heavy-rain method is a logistic direct model (BSS 0.102); the raw ensemble scores 0.070 |
| "Raw ensemble beats post-processing for rare events" | Withdrawn | True only on the shorter 22-month record; with the 2024 monsoon added, direct event models win |
| BSS 0.67 / 0.84 from `fast_experiments.py` | Withdrawn, script deleted | That script used simulated forecasts (ERA5 plus noise), not real NWP output |
| "Transformers are missing" | Wrong | `research/evaluate.py` already evaluates a Transformer and a QRNN |
| Tables of rain_35 / heat / dry-day BSS in the old report | Withdrawn | Numbers were not from any result file; see section 4 |

The underlying bug fix from that round stands: `research/experiments.py` chose hazard methods from a list that left out
`raw_ens` and `mos_quantiles`. It now compares all five methods, and the backend can serve any of them.

## 2. Data

| Source | Use | Period |
|---|---|---|
| GFS, ECMWF IFS 0.25°, ICON lead-time forecasts (Open-Meteo previous-runs archive) | Predictors | 2024-03-01 onward (was 2025-01-01) |
| ERA5 (Open-Meteo archive) | Temperature target, 1991–2020 climatology | 1991 onward |
| IMD 0.25° gauge-gridded rainfall (imdpune.gov.in) | Rain target for the deployed model, independent rain check | 2024–2025 (IMD publishes a year late) |
| IMD synoptic station Palakkad, WMO 43335 (FM-12 reports via NOAA ISD) | Independent point verification | 2024-01 to 2025-08-24 |
| NASA POWER | Secondary check | 2024-03 onward |

69,252 pairs in the evaluation run (12 locations, leads 1–6), up from 47,148. Sreekrishnapuram is dropped because it
shares Alathur's ERA5 and GFS grid cells; several other locations share one model's cell, so the 12 locations are not 12
independent samples.

Meteostat was examined and rejected: for Palakkad its 2025 rainfall is entirely `metno_forecast` (model output) and
about a third of its temperatures are too. NOAA's ISD archive holds the underlying SYNOP reports. Parsing rules are
in `research/dataset.py: station_obs()`, with a self-check. The station's 24-hour rain agrees with IMD gridded rain at
r = 0.81 once it is assigned to the previous day, and the rule that a missing rain group means 0 mm was checked against
IMD (those days average 0.6 mm).

## 3. Continuous forecasts (CRPSS vs 1991–2020 climatology)

| Method | Tmax | Tmin | Rain | Rain vs IMD | Station Tmax / Tmin / Rain |
|---|---|---|---|---|---|
| Raw ensemble | −1.6% | −57.0% | 9.9% | 5.4% | 1.7% / −34.6% / 5.4% |
| Linear MOS | 26.6% | 21.0% | 11.8% | 4.7% | 20.9% / 14.7% / 10.2% |
| LightGBM quantile | 26.1% | 21.0% | 19.6% | 14.4% | 20.8% / 9.3% / 11.9% |
| QRNN | 28.7% | 26.3% | 20.9% | 14.9% | 24.4% / 13.1% / 15.1% |
| Transformer | 26.6% | 25.0% | 22.5% | 14.9% | 22.7% / 12.4% / 14.3% |

Against the station, every post-processor beats the raw ensemble for every variable (Diebold–Mariano p ≤ 0.003).
Chronological test (train 2024–2025, test 2026): Tmax 32.4%, Tmin 23.1% (QRNN), rain 12.7% (Transformer).

## 4. Hazards (Brier skill vs climatology, ERA5)

| Hazard | Base rate | Deployed method | BSS | Raw ensemble BSS |
|---|---|---|---|---|
| Heavy rain ≥ 64.5 mm | 0.9% | Logistic | 0.102 | 0.070 |
| Rain ≥ 35.5 mm | 3.6% | Logistic | 0.185 | 0.133 |
| Heat ≥ 35 °C | 16.5% | MOS quantiles | 0.306 | 0.012 |
| Heat ≥ 36 °C | 12.0% | MOS quantiles | 0.361 | 0.024 |
| Dry day < 1 mm | 41.2% | Logistic | 0.253 | 0.032 |

Heavy rain rests on 648 event rows (6 leads × about 108 location-days), so its interval is wide.

## 5. Which rain "truth"?

ERA5 daily rain at Palakkad correlates r = 0.38 with the gauge and is 3.4 mm/day too dry; IMD gridded rain correlates
0.79, and even the raw day-1 forecasts reach 0.53–0.55. `research/rain_truth.py` trains each method on ERA5 and on IMD
rain with the same folds (2024-03 to 2025-12) and scores both against the gauge, IMD and ERA5.

| Method | CRPS vs station: ERA5-trained → IMD-trained | p | CRPS vs IMD | CRPS vs ERA5 |
|---|---|---|---|---|
| QRNN | 5.301 → **5.155** | 0.030 | 4.479 → **4.276** | 3.478 → 3.710 |
| LightGBM | 5.495 → 5.310 | 0.005 | 4.474 → 4.398 | 3.588 → 3.845 |
| Transformer | 5.355 → 5.228 | 0.14 | 4.477 → 4.296 | 3.403 → 3.747 |
| Linear MOS | 5.664 → 5.667 | 0.97 | 5.058 → 4.849 | 3.960 → 3.859 |

Each model wins on the data it was trained to imitate. Picking the rain model by ERA5 score selects the Transformer;
against real rain the IMD-trained QRNN is best. **Deployed: QRNN trained on IMD rain**, chosen automatically by
`research/update.py: select_rain_method()` each month. Caveat: IMD's gridding probably includes this station's gauge,
so the station is not fully independent of the IMD-trained models. It is still independent of ERA5.

## 6. What runs automatically

`research/update.py` runs as a daily Windows task. It fetches the new days incrementally, rebuilds the pairs, verifies
logged live forecasts, refits weekly, and re-evaluates monthly (evaluation, hazard experiments, rain-truth, rain-method
selection, refit). It is robust to a killed run: the stale lock is detected by process id, and every data file is
written to a temp file and swapped in. The backend reloads models when `meta.json` changes.

## 7. Limitations a reviewer will raise

1. One public station inside the district, and its NOAA feed ends 2025-08-24. KAU and IMD AWS data (on request from
   dsp.imdpune.gov.in) would add stations.
2. 32 months of forecasts; heavy-rain and stage-specific results have wide intervals.
3. Locations share grid cells; spatial independence is limited.
4. No yield or damage records, so decision value is estimated (relative economic value), not measured.
5. No comparison with IMD's operational Meghdoot advisories yet (bulletins must be collected by hand).
6. `data/palakkad_crop_climate_knowledge.csv` lists a 16–20 °C flowering optimum for rice, which is not credible
   (cold sterility occurs below about 20 °C); it is used only by the chat advisor and should be corrected.
