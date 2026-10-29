# Design: ML post-processing of NWP forecasts for crop-stage hazard alerts (Palakkad)

Status: approved by project owner 2026-10-29 ("full access, do the best project").

## Why the old research claim was dropped

Audit of the previous Phase II pipeline (`research_analysis/data/extended/palakkad_master_extended.csv`):

- The label `CCSI` is exactly `0.30*S_T + 0.38*S_SM + 0.22*S_TP + 0.10*S_W` (R^2 = 1.000) of the same
  weather that was fed to the models. `S_T` is ~0 everywhere and `S_TP` is ~0 on almost all days, so CCSI is
  effectively low-soil-moisture plus wind. Same-day "classification" reaches 98.6% by re-learning the formula.
- With a clean year-blocked split (terciles fitted on train years only), copying today's class (persistence)
  beats LightGBM at every horizon: +1 d 88.2% vs 86.8%, +3 d 79.7% vs 64.7%, +7 d 72.4% vs 51.6%.
  The previously reported ~86% was never compared against persistence.
- Four of the five "taluks" in that file are near-duplicates (Tmax correlation 0.98-0.99).

## Research question

Does ML post-processing of operational NWP forecasts (GFS, ECMWF IFS, ICON) improve the skill and
decision value of crop-stage-specific weather-hazard alerts for rice in Palakkad district, Kerala, at lead
times of 1-6 days (ICON archive has no complete day-7 forecasts)?

Targets are **future observed weather** (not an index computed from the inputs), so there is no circularity.

## Data

| Item | Source | Period |
|---|---|---|
| Lead-time forecasts, hourly -> daily Tmax/Tmin/precip, leads 1-7 d | Open-Meteo Previous Runs API: `gfs_seamless`, `ecmwf_ifs025`, `icon_seamless` | 2025-01-01 -> latest |
| Reference "truth" | ERA5 via Open-Meteo archive API (`era5`) | 1991 -> latest |
| Independent truth (robustness) | NASA POWER daily | same |
| Climatology | ERA5 1991-2020 per location and day-of-year | - |
| Locations | 13 points in `data/palakkad_taluk_crop_map.csv` | - |
| Crop stages and thresholds | `data/palakkad_rice_stage_calendar.csv`, `data/palakkad_crop_stress_thresholds.csv` | - |

Lead N means the value of the run issued N days before the valid date (Open-Meteo `previous_dayN`).

## Methods (per variable, one model with lead as a feature)

Baselines: each raw NWP model; multi-model mean; ERA5 climatology quantiles; linear quantile regression on the
same features. Proposed: LightGBM quantile regression (quantiles 0.05..0.95), features = the three raw forecasts,
their mean and spread, lead, day-of-year harmonics, location latitude/longitude/elevation, climatological mean.

## Hazards (event definitions from IMD categories and the project's KAU-based threshold table)

- Heavy rain: daily precip >= 64.5 mm (IMD "heavy"); also >= 35.5 mm.
- Heat: Tmax >= 35 C (rice flowering threshold), >= 36 C (vegetative threshold).
- Dry day: precip < 1 mm (drives dry-spell alerts in moisture-critical stages).

Event probabilities come from the predictive quantiles. Stage relevance (germination: heavy rain; flowering:
heat; grain filling: dry) is applied to report stage-specific alert skill.

## Evaluation

- Blocked cross-validation by calendar month with a 7-day buffer (short record; every season is tested).
  Sensitivity check: chronological hold-out (train 2025, test 2026).
- Deterministic: MAE, RMSE, bias. Probabilistic: CRPS (quantile approximation), CRPSS vs climatology,
  PIT/coverage of the 90% interval. Events: Brier score, BSS, reliability, ROC AUC, POD/FAR at p=0.5,
  cost-loss relative economic value.
- Uncertainty: moving-block bootstrap 95% CIs; Diebold-Mariano test on daily score differences.
- Everything is written to `research/results/metrics.json`; figures and the app read only from there.

## Live system

`backend/nwp_advisory.py` pulls today's GFS/ECMWF/ICON forecast, applies the saved post-processing models, and
returns daily quantiles, hazard probabilities, and stage-aware advice. `research/monitor.py` re-scores past
live forecasts once ERA5 becomes available (~5-day latency).

## Repository clean-up

- Remove simulated/synthetic/random research outputs (fabricated DSSAT comparison, simulated SHAP, synthetic
  NDVI, random stress heatmap, hand-typed climate projections) and the CCSI-based research scripts.
- Remove hard-coded credentials; read from environment only.
- New `research/` package replaces `research_analysis/` tracked content; raw downloads are gitignored,
  the compact paired dataset and the results are tracked so results reproduce from a clone.

## Known limitations (to be stated in the paper)

- ~22 months of multi-model lead-time forecasts; rare events (>=64.5 mm) have wide confidence intervals.
- ERA5 is a reanalysis, not station truth; NASA POWER is used as a second reference. IMD station data would
  strengthen the study if the project obtains it.
- Hazards are weather-based; no yield or field-observed crop damage is used.

## Decisions made during implementation

- **Lead days 1-6.** ICON's archive (Open-Meteo Previous Runs) has no complete day-7 forecasts, so the fair
  three-model comparison and the live service stop at day 6.
- **Duplicate grid cells.** Alathur and Sreekrishnapuram share the same ERA5 and GFS cells (identical rainfall;
  temperatures differ only by Open-Meteo's elevation adjustment), so Sreekrishnapuram is dropped: 12 locations.
  Several other locations share one model's cell; this limits spatial independence and is stated in the paper.
- **Hyper-parameters chosen on 2025 only.** `research/tune.py` compares three LightGBM settings on an inner split
  (train Jan-Sep 2025, validate Oct-Dec 2025). The first, lightly regularised run was over-confident
  (90% intervals covered only 70-75%); the stronger setting was chosen by mean relative CRPS. The cross-validated
  results are then produced with that fixed setting.
- **Diebold-Mariano bug fixed** before reporting (the statistic was computed on a demeaned series and was always 0);
  `python -m research.metrics` now checks the test on synthetic data.
- **Any point in the district.** `/api/forecast/point` applies the models to that point's own NWP forecasts and
  elevation, using the nearest verified location's climatology. Skill is verified only at the 12 locations.

## Future extensions

1. **Station truth:** verify against IMD and KAU (Pattambi RARS) station observations instead of reanalysis only.
2. **Longer record:** the archive grows every day; re-run `fetch -> dataset -> tune -> evaluate` each season and
   report how skill changes with training length.
3. **Finer resolution:** ERA5-Land (~9 km) or IMD 0.25 deg gridded rainfall as the reference to resolve more of the
   district's terrain (Western Ghats, Palakkad Gap, Attappadi rain shadow).
4. **Crop outcomes:** link alerts to satellite vegetation anomalies (MODIS/Sentinel-2) or block-level yield and
   crop-insurance records to measure whether alerts precede real damage.
5. **More crops:** banana, coconut and vegetables, using their stage calendars and thresholds.
6. **Delivery:** Malayalam SMS / WhatsApp alerts through a real gateway, with farmer feedback logged for evaluation.
7. **Other districts:** the pipeline only needs a location file; extending to other Kerala districts tests
   transferability, and a federated set-up would keep district data local.
