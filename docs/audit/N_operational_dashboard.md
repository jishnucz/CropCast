# N. Operational performance dashboard: an extension of the Accuracy page, not a second one

Design only. Data comes from the verification engine ([M](M_verification_engine.md)); the sample-size rules come from the power analysis in [Q](Q_current_state_audit.md#risk-9-statistical-power-confirmed-and-quantified) (risk 9).

## Contents

1. What exists and what to keep
2. Layout
3. The 14 charts
4. Filters and labels
5. Minimum-sample rules
6. API endpoints
7. Frontend components
8. Showing weak results

---

## 1. What exists and what to keep

| Existing | What it shows | Keep or change |
|---|---|---|
| **Accuracy page, research view** (`frontend/src/components/AnalysisResearch.jsx`) | CV verification against ERA5, IMD rain and stations; hazards; stage events; significance; NASA POWER; 2026 hold-out; experiments; rain truth | **Keep** as the "Research record" tab. **[modify]** Fix two labels: the pooled three-station table titled "Checked against the Palakkad weather station" (`AnalysisResearch.jsx:175`), and its ERA5-climatology baseline shown as "the 1991–2020 average" (Q risk 6) |
| **Plain-language accuracy** (`frontend/src/components/PlainAccuracy.jsx`) | Served-forecast errors at stations, rain meaning, heat caveat, decision record, official comparison, one live line | **Keep** for farmers. **[modify]** The live line (`PlainAccuracy.jsx:83`; `frontend/src/i18n.js:19`) follows the §5 rules and states its real start date and sample size |
| `GET /api/research/results` (`backend/app.py:124-134`) | `metrics.json` plus the methods in use | Keep (frozen research results) |
| `GET /api/research/served`, `/track-record` (`app.py:155-171`) | `served.json`; the decision record | Keep (frozen research results) |
| `GET /api/research/live` (`app.py:174-180`) | `live_verification.json` from `research/monitor.py` | **Replace** with `/api/verify/*` (§6), keeping the path as a thin alias until the frontend moves |

**The dashboard is a new tab, "Live record"**, beside "Research record", on the same Accuracy page. The research tab shows the frozen paper results (O §1). The live tab shows the as-issued record. They never share a chart.

---

## 2. Layout

Wireframe in words, top to bottom.

**Status strip** (`PipelineStatus` **[new]**). One line, always visible:

> Last issue archived 07:01 IST today · stations reporting 3/3 · 4 observations awaiting · record since 3 Nov 2026 (2 days).

Red if `archive.issue` was missed (L §8). Data comes from `data_quality_reports`.

**Panel A: Yesterday's forecast against yesterday's weather** (`YesterdayCards` **[new]**)

- **Default view:** the latest fully observed day at Palakkad, the station inside the district.
- **Cards:** one each for Tmax, Tmin, rain (08:30 → 08:30), afternoon RH (12 UTC) and wind (12 UTC).
- **Each card shows:**
  - the observation, with a source badge (`station_direct` or `rain_gauge`, and the revision);
  - a list of models with their lead-1 forecast, 80% range and error.

Only models with **both** an archived as-issued forecast **and** a `verified` observation are listed. Otherwise the card shows "awaiting observation (SYNOP 03 UTC not yet received)" or "no forecast archived". Nothing is filled in.

The model list per variable:

| Variable | Models listed |
|---|---|
| Tmax, Tmin, rain | GFS, ECMWF, ICON (raw), raw ensemble, EMOS (unc.), the final CropCast forecast (served), and shadow MOS, LightGBM, QRNN and Transformer, marked "research only" |
| RH, wind | Raw GFS, ECMWF and ICON only. CropCast doesn't post-process them; the card says so |

The served temperature forecast against the station is labelled `TEMP_DAY_APPROX` (M §3.2).

**Panels B–L:** the charts in §3, arranged as tabs (Trends · Models · Rain · Calibration · Lead time · Map · Seasons · Extremes · Decisions · Data quality).

---

## 3. The 14 charts

`charts.jsx` and `FanChart` already exist in `frontend/src/components/`; reuse them.

| # | Chart | Component | Notes |
|---|---|---|---|
| 1 | Forecast against actual over time | `SeriesChart` (built on `FanChart`) | Median and 80% band against the observation dots; one model at a time, others toggled |
| 2 | Daily error | `ErrorBars` **[new]** | Bars of daily error with a rolling 30-day MAE line |
| 3 | MAE by model | `CompareTable` and bar **[new]** | With bootstrap 95% CI and n |
| 4 | RMSE by model | Same | — |
| 5 | Mean bias | Same | Signed, with CI |
| 6 | Rain forecast against actual | `RainPanel` **[new]** | Daily bars (observed) and the forecast median with the P(≥ 5 mm) dot; contingency table at 2.5, 5, 35.5 and 64.5 mm (POD, FAR, CSI, frequency bias; n events) |
| 7 | Probability calibration | `ReliabilityPanel` **[new]** | Forecast probability against observed frequency per threshold |
| 8 | Reliability diagram with bin counts | Same | 10 bins; the count is printed in every bin; bins with < 10 cases are hollow (§5) |
| 9 | CRPS by model | `CompareTable` | Exact CRPS for served rows plus 19-level QS-CRPS for all; `crps_levels` shown (M §7) |
| 10 | Quantile coverage | `CoveragePanel` **[new]** | 80% and 90% PICP with CI, and coverage for each of the 19 quantiles against the diagonal |
| 11 | Performance by lead | `LeadChart` **[new]** | Both lead definitions (toggle): issue-day lead and hours since initialisation |
| 12 | Performance by location on a map | `DistrictMap` **[modify]** (`frontend/src/components/DistrictMap.jsx`) | Colour by CRPSS or MAE. Station markers use station truth; the other 11 locations use ERA5, **with a hatched style and a "reanalysis" label** |
| 13 | Monthly and seasonal | `SeasonBars` **[new]** | Seasons per M §7; a grey band shows the same season in the 2024–2026 research record for context (O §3) |
| 14 | Extreme rain | `ExtremesTable` **[new]** | Every day ≥ 64.5 mm (and ≥ 35.5 mm): observed amount, what each model said (P and median), hit or miss, and for comparison the official IMD forecast where a KAU bulletin exists (`research/data/kau_bulletin_forecasts.csv`) |

Plus `DecisionRecord` **[new]**: live go/check/avoid outcomes per job against the research record (`served.json` `decisions`).

---

## 4. Filters and labels

**Filters:**

- date range;
- variable;
- model (several allowed);
- lead (with its definition);
- location;
- **reference dataset**: station SYNOP, rain gauge, IMD gridded, ERA5 reanalysis, IMERG satellite (NASA POWER is MERRA-2/GEOS-IT model output, so it is not offered as a reference);
- **archive class**: `as_issued` by default, `backfilled`, or `reconstruction`;
- **match class**: `exact` or `TEMP_DAY_APPROX`.

**Labels that every number carries.** Every panel prints a footer such as:

> Reference: IMD SYNOP station (station_direct) · as issued · exact window RAIN_0830 · n = 41 days, 123 pairs · metric code v1.2

**Mixed references are not allowed in one chart.** A chart mixes reference datasets only if each series is labelled and coloured by reference. A single number never pools references (rule 3; Q risk 6).

---

## 5. Minimum-sample rules

The rules depend on how fast uncertainty shrinks with autocorrelated daily data.

**Justification**

- **Effective sample size.** With lag-1 autocorrelation ρ, n_eff ≈ n (1 − ρ)/(1 + ρ). The daily score differences at the stations have ρ = 0.3–0.7 for temperature and about 0–0.3 for rain (`docs/audit/analysis/power_analysis.json`).
- **For n = 30 days and ρ = 0.5**, n_eff ≈ 10. A daily absolute-error spread of about 1 °C then gives a 95% half-width of about 1.96 / √10 ≈ 0.6 °C on an MAE of about 1.2–1.6 °C: usable only as an early indication.
- **At 90 days**, about ±0.36 °C.

**The rules**

| What is shown | Hidden when | Shown grey, labelled "early, wide uncertainty", when | Shown normally when |
|---|---|---|---|
| MAE, RMSE, bias, CRPS per (model, variable, lead, location) | n < 30 days | 30–89 days | ≥ 90 days. Always with a bootstrap 95% CI (moving blocks of 7 days, `research/metrics.py:68-75`) |
| Event scores (Brier, BSS, POD, FAR, CSI) | < 20 observed events | 20–49 events | ≥ 50 events. A POD of 0.5 from 20 events has SE ≈ √(0.25/20) ≈ 0.11 |
| Reliability bin | < 10 cases (hollow marker, no line) | — | ≥ 10 cases |
| 80% coverage, "calibrated" label | < 100 pairs | — | ≥ 100 pairs **and** the 95% CI contains 0.80 |
| "Model A is better than B" | Always hidden unless both conditions hold | — | DM test on ≥ 90 days with Holm-adjusted p < 0.05 **and** the CI of the difference excludes 0 |

**When a comparison isn't decided.** The panel says:

> No detectable difference yet. At the current difference (δ) and day-to-day variability (σ), telling them apart needs about N days.

N is computed from the live δ and σ_LR with the formula in Q risk 9. The research-based expectation for the brief's example is decades for EMOS against QRNN (Tmax), 445 days for EMOS against LightGBM, and about 6 months for calibrated against uncalibrated.

**"Accuracy %" is never shown.** Allowed alternatives, always with the definition and n:

- "Share of days within ±2 °C" (temperature);
- "Of the days CropCast called good for spraying, the share with < 5 mm" (decisions).

---

## 6. API endpoints

New router `backend/verify_api.py` **[new]**, mounted in `backend/app.py` **[modify]**. All endpoints are read-only and served from pre-aggregated tables (`model_performance_daily`), with a 15-minute cache, like the other `/api/research/*` endpoints.

**Every response carries a `meta` object:**

```json
{"reference_source": "ogimet_synop", "reference_category": "station_direct", "archive_class": "as_issued",
 "match_class": "exact", "metric_code_version": "1.0", "computed_utc": "2026-11-05T15:30:00Z",
 "sample_rule": "early", "n_days": 41, "n_pairs": 123}
```

| Method and path | Parameters | Response (beyond `meta`) |
|---|---|---|
| `GET /api/verify/status` | — | `{last_issue_utc, last_obs_utc_by_source, awaiting: {source: n}, missing_issue_days: [...], quality_report_date, record_start: {location: date}}` |
| `GET /api/verify/daily` | `date`, `location`, `reference` | `{date, location, variables: {tmax: {window, status, observation: {value, unit, qc_status, revision} \| null, forecasts: [{model, model_version, served, shadow, lead_day_issue, init_time_utc, median, p10, p90, error}]}}}` |
| `GET /api/verify/series` | `variable`, `model`, `lead`, `lead_type`, `location`, `reference`, `from`, `to`, `archive_class` | `[{date, median, p10, p90, observation, error, status}]` |
| `GET /api/verify/summary` | `variable`, `group_by` = model \| lead \| location \| season \| month, plus the filters | `[{group, n_days, n_pairs, mae, mae_ci, rmse, bias, bias_ci, crps, crps_ci, crps_levels, coverage80, coverage80_ci, sample_rule}]` |
| `GET /api/verify/compare` | `variable`, `a`, `b`, plus the filters | `{n_days, delta, ci95, dm_p, holm_p, family_size, days_needed_estimate, verdict: "a_better" \| "b_better" \| "no_detectable_difference" \| "insufficient_data"}` |
| `GET /api/verify/reliability` | `variable`, `threshold`, `op`, `model`, plus the filters | `{bins: [{p_mean, obs_freq, n}], brier, bss, bss_ci, n_events, sample_rule}` |
| `GET /api/verify/extremes` | `threshold`, `from`, `to`, `location` | `[{date, location, observed, official: {value} \| null, models: [{model, p, median}], hit}]` |
| `GET /api/verify/decisions` | `job`, `from`, `to` | `{live: {n, share_go, go_ok, wait_spoiled, relative_value, sample_rule}, research: <served.json decisions[job]>}` |

**Authentication:** none is needed (aggregate, non-personal data), matching `/api/research/*`.

---

## 7. Frontend components

| File | Change |
|---|---|
| `frontend/src/components/LiveRecord.jsx` **[new]** | Tab container, filters, status strip |
| `YesterdayCards.jsx`, `SeriesChart.jsx`, `ErrorBars.jsx`, `CompareTable.jsx`, `RainPanel.jsx`, `ReliabilityPanel.jsx`, `CoveragePanel.jsx`, `LeadChart.jsx`, `SeasonBars.jsx`, `ExtremesTable.jsx`, `DecisionRecord.jsx`, `PipelineStatus.jsx` **[new]** | One per panel; reuse `charts.jsx` and `FanChart` |
| `frontend/src/components/AnalysisResearch.jsx` **[modify]** | Becomes the "Research record" tab; fix the two labels (§1) |
| `frontend/src/components/PlainAccuracy.jsx` **[modify]** | The live line uses `/api/verify/summary` with §5 rules; real start date |
| `frontend/src/components/DistrictMap.jsx` **[modify]** | Metric overlay mode; reanalysis hatching |
| `frontend/src/i18n.js`, `i18n_more.js`, `i18n_tahi.js` **[modify]** | Keys in all four languages: the "awaiting observation", "early, wide uncertainty" and "no detectable difference yet" texts |

Keep the main dashboard as fast as it is now:

- the live tab loads lazily;
- charts request at most 2 years by default.

---

## 8. Showing weak results

A **"Where the forecast is weak"** strip at the top of the live tab lists every group where skill against climatology is ≤ 0 with an adequate sample. It is generated, never hand-written. Today's research record would show:

- **Heat days ≥ 35 °C:** Brier skill against station climatology −0.22 at Palakkad and −0.36 at Thrissur (`research/results/served.json` `variables.tmax.by_station.*.calibrated.events.heat_35.bss_vs_station_clim`).
- **Extreme rain amounts underestimated:** on days ≥ 64.5 mm the median forecast averaged 25.8 mm (`README.md:42-43`; `served.json` `variables.precip.extremes`).
- **Uncalibrated EMOS Tmin under quarterly retraining:** not better than ERA5 climatology, CRPS 0.688 vs 0.685 (`research/results/metrics.json` `rolling_origin.vs_station.tmin`).

The live strip uses the same rule on the as-issued record once samples allow (§5).
