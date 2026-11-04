# M. Verification engine: matching every archived forecast to the right observation

Design only. It builds on the archive in [L](L_daily_ingestion_architecture.md); current-state evidence is in [Q](Q_current_state_audit.md).

## Contents

1. Daily workflow (worked example)
2. Leads and cut-offs
3. Accumulation windows (the match key)
4. Time zones and units
5. Observation quality control
6. Verification records and status machine
7. Metrics
8. Spatial and temporal verification
9. Revisions
10. Tests

---

## 1. Daily workflow (worked example)

Valid date **Wednesday 4 November 2026**. IST = UTC + 5:30.

| When (IST) | Event | Records |
|---|---|---|
| 29 Oct – 3 Nov, 07:00 | Farmer issues I(29 Oct) … I(3 Nov) include IST day 4 Nov at issue-day leads 6 … 1 (the app shows tomorrow onward, `backend/nwp_advisory.py:534`) | Served and shadow forecasts, `archive_class = as_issued` |
| 29 Oct – 4 Nov, 14:30 and 02:30 | 00 and 12 UTC Single Runs: every run initialised before a window's start covers that window (§2) | NWP runs, `as_issued` |
| 4 Nov, 19:30 | SYNOP 12 UTC 4 Nov arrives: Tmax for 4 Nov (`TMAX_SYNOP12`) | `observation_received`, then QC |
| 5 Nov, 10:00 | SYNOP 03 UTC 5 Nov: Tmin for 5 Nov (night of 4→5) and 24 h rain **labelled 4 Nov** (`RAIN_0830`, 08:30 IST 4 Nov → 08:30 IST 5 Nov) | As above |
| 6 Nov, 02:30 | IMERG Late, half-hourly to 5 Nov 08:30 IST (complete about 22:30 IST on 5 Nov, 14 h behind): `RAIN_0830` 4 Nov as `satellite_estimate` (implemented: `research/verify/imerg.py`) | Separate reference |
| about 9–10 Nov | ERA5T hourly for 4 Nov: every window rebuilt from hours (`reanalysis`) | Separate reference |
| about Jan–Feb 2027 | ERA5 final replaces ERA5T | Revision 2; affected records re-verified (§9) |
| about 2027 | IMD gridded 2026 published | `gridded_observation` |
| 20:00 daily | Matcher runs after the evening SYNOP; nightly aggregation at 21:00 (N) | `forecast_verification`, `model_performance_daily` |

**No observation, no record.** A forecast for 5 Nov is never compared with an observation for 4 Nov: the window bounds are part of the join key (§3). If the 03 UTC report for 5 Nov hasn't arrived, the record stays `awaiting_observation`. Nothing is estimated (§6).

---

## 2. Leads and cut-offs

Two lead definitions are stored. They are never mixed.

| Name | Definition | Used for |
|---|---|---|
| `lead_hours` | `valid_end_utc − init_time_utc` (and `valid_start_utc − init_time_utc` as `lead_start_hours`) | Science: skill against true forecast age |
| `lead_day_issue` | IST calendar days between the farmer-issue date and the valid date: 1 = tomorrow (`backend/nwp_advisory.py:533-539`) | What the farmer saw |

**Cut-off rules:**

1. **Eligibility.** A forecast is eligible for a window only if `init_time_utc ≤ valid_start_utc`. A partly elapsed window is never scored. For a farmer issue, the cut-off is `retrieval_time_utc < valid_start_utc`.
2. **"Lead day N" for a run-based forecast.** The window start is between `24(N−1)` and `24N` hours after initialisation.
   - Example: the 00 UTC 4 Nov run covers `RAIN_0830` 4 Nov (starts 03 UTC, 3 h later) at lead day 1, and `TMAX_SYNOP12` 5 Nov (starts 12 UTC 4 Nov, 12 h later) at lead day 1.
   - The 00 and 12 UTC runs are reported separately (`cycle`).
3. **"Lead day N" for the farmer forecast.** It is the forecast from the issue on IST date D − N. If an issue date has more than one issue (2026-11-04 had two scheduled runs, Q risk 4):
   - the first successful scheduled issue (`retrieval_seq = 1`) is the primary;
   - the others are kept and flagged `superseded_same_day`;
   - this replaces `monitor.read_log`'s implicit keep-first (`research/monitor.py:38-39`).
4. **Reconstruction rows** (`previous_dayN`) carry `init_time_source = previous_runs_offset` and lead N as defined by the provider (≈ 24·N h before each valid hour, S1). They are verified only in the research class (L §5).

---

## 3. Accumulation windows (the match key)

A forecast and an observation match only if **all** of these are equal:

- `location_id` (or grid cell);
- `variable`;
- `accumulation_window`;
- `valid_start_utc` and `valid_end_utc`;
- canonical `unit`.

Because the archive keeps **hourly** forecasts (L §3), every window below can be derived *exactly* from any run.

### 3.1 Window codes

Forecast rules use Open-Meteo hourly conventions: precipitation is the "preceding hour sum", temperature is "instant" (S6, V).

| Code | UTC definition, for label D | Forecast derivation from hourly | Observations with the same window |
|---|---|---|---|
| `RAIN_0830` | [03:00 D, 03:00 D+1) = 08:30 IST D → 08:30 IST D+1 | Sum of values stamped 04:00 D … 03:00 D+1 (as `research/fetch.py:107-114`) | SYNOP 24 h total in the 03 UTC D+1 report (`rain_gauge`, `research/dataset.py:62-64, 89, 177`); IMD gridded day D+1 relabelled D (`dataset.py:35-43`); ERA5 hourly sum; IMERG half-hourly sum |
| `RAIN_OM_ISTDAY` | [17:30 D−1, 17:30 D): hour-ending stamps 00:00–23:00 IST | As `fetch.py:72-79` with `timezone=Asia/Kolkata` | ERA5 daily from the Open-Meteo archive with the same time zone (`fetch.py:159-161`) |
| `RAIN_UTCDAY` | [00:00 D, 24:00 D) | Sum of values stamped 01:00 D … 00:00 D+1 | IMERG daily (S12), once an Earthdata account exists; not NASA POWER, whose rain here is model output |
| `TMAX_SYNOP12` | (12:00 D−1, 12:00 D], about 17:30 IST to 17:30 IST | Maximum of instants in the window | SYNOP `1snTxTxTx` in the 12 UTC D report (`dataset.py:60, 76-78`; ISD "240" = a 24 h period). **Open question:** if IMD's 12 UTC maximum covers only the daytime period, the window becomes (03:00 D, 12:00 D]. WP3 computes both and reports their agreement. |
| `TMIN_SYNOP03` | (03:00 D−1, 03:00 D], the night before 08:30 IST D | Minimum of instants | SYNOP `2snTnTnTn` in the 03 UTC D report (`dataset.py:61, 79`) |
| `TMAX_ISTDAY`, `TMIN_ISTDAY` | Stamps 00:00–23:00 IST of D | Maximum or minimum of instants | ERA5 daily (same time zone) **only** |
| `INST_hhUTC` (RH, wind, pressure, T) | The instant hh:00 UTC on D | The hourly value at hh | SYNOP at hh (T and Td give RH, §4) |
| `TMEAN_SYNOP` | (Tmax_SYNOP12 + Tmin_SYNOP03)/2 for D | Same formula from the forecast | Same formula from SYNOP (WMO-style daily mean) |

### 3.2 The served product and the station windows

The served temperature product is defined on `TMAX_ISTDAY` and `TMIN_ISTDAY` (trained on ERA5 IST days, `research/evaluate.py:92-98`; `research/served.py:87-89`), while the station reports `TMAX_SYNOP12` and `TMIN_SYNOP03`. So:

1. **Raw NWP and shadow models** are verified on the **exact** station windows: their hourly inputs are archived and their aggregates recomputed.
2. **The served product** against station truth is a declared compatibility class, `TEMP_DAY_APPROX`:
   - computed and reported separately, never pooled with exact matches;
   - shown with its measured window mismatch: the share of days where the forecast's own hourly series gives a maximum on `TMAX_ISTDAY` that differs by more than 0.5 °C from `TMAX_SYNOP12`, and likewise for Tmin.

   This is how the research results were produced (Q risk 7). The research item in K §3 (train on station windows) would remove the class.
3. **Rain** for the served product is already `RAIN_0830` on both sides, so it is exact.
4. **Forbidden.** `RAIN_OM_ISTDAY` forecasts against gauges, and anything against a different window code. This rules out the current `metrics.json` `vs_station`/`vs_imd` rain comparisons and the live monitor's ERA5 rain (Q risk 7). The matcher **raises** on such a join (test M-T3).

---

## 4. Time zones and units

**Time zones**

- Stored timestamps are ISO-8601 UTC.
- IST windows are derived with the fixed offset +05:30 (no daylight saving in India); the code exists in `backend/nwp_advisory.py:104`.
- Open-Meteo requests use `timezone=GMT`, so the response is in UTC: `utc_offset_seconds = 0`, checked at ingestion (L §7). The current `timezone=Asia/Kolkata` requests are converted at ingestion.
- SYNOP times are UTC by definition.
- IMD gridded "day D" means the 24 h ending 08:30 IST on D (`dataset.py:35-36`).

**Units.** Canonical units: °C, mm, %, m s⁻¹, hPa, degrees. Conversions (versioned in `research/verify/units.py` **[new]**):

| From | To | Factor |
|---|---|---|
| K | °C | − 273.15 |
| km h⁻¹ (Open-Meteo default) | m s⁻¹ | ÷ 3.6 |
| knots (SYNOP `iw` = 3 or 4) | m s⁻¹ | × 0.514444 |
| m s⁻¹ (`iw` = 0 or 1) | m s⁻¹ | × 1 |
| kg m⁻² s⁻¹ | mm day⁻¹ | × 86,400 |
| ISD tenths | units | ÷ 10 (as `dataset.py:54, 85`) |

**Relative humidity** from SYNOP T and Td uses the Magnus formula (coefficients 17.625 and 243.04 °C), recorded as `rh_formula_version`.

**Unit gate.** Matching refuses unequal canonical units and unknown units (test M-T4).

---

## 5. Observation quality control

Each check sets `qc_flags`; `qc_status` = `passed`, `flagged` or `failed`.

| Check | Rule (Palakkad, Thrissur, Coimbatore) | Status |
|---|---|---|
| Range | Tmax 18–46 °C; Tmin 10–32 °C; Tmax ≥ Tmin; 24 h rain 0–500 mm; RH 5–100%; wind 0–60 m s⁻¹; station pressure 900–1,030 hPa | `failed` |
| Decoding | Report parses under `decoder_version`; `NIL` → missing (as `dataset.py:126, 194`) | `failed` |
| Indicator | Rain indicator `iR` = 3 means 0 mm and `iR` = 4 means not observed (`dataset.py:121-123, 150-153`); the ISD omitted-group rule (`dataset.py:62-64, 87-88`) is applied only to ISD | — |
| Step | Tmax change from the previous day > 8 °C, or Tmin > 6 °C | `flagged` (kept, reviewed) |
| Cross-source | Station rain ≥ 20 mm while ERA5 and IMERG both show < 1 mm (or the reverse) | `flagged` |
| Duplicate or conflict | Same station and time with different report texts → the newer becomes a revision (§9) | — |
| Persistence | The same value 5 days running for T | `flagged` |

Thresholds are proposals for the owner to review. The current code applies 5–50 °C and 0–600 mm (`dataset.py:55, 160-161`); these are tightened because they are a QC flag, not a hard filter.

**Training use.** Only `passed` observations enter training sets (O §2). `flagged` observations enter verification only after manual acceptance, which is logged.

---

## 6. Verification records and status machine

### 6.1 Tables

```sql
CREATE TABLE forecast_verification (
  id INTEGER PRIMARY KEY,
  forecast_value_id INTEGER NOT NULL REFERENCES forecast_values(id),
  observation_id INTEGER REFERENCES weather_observations(id),   -- NULL while awaiting
  observation_revision INTEGER,
  reference_source TEXT NOT NULL, reference_category TEXT NOT NULL,
  match_class TEXT NOT NULL CHECK (match_class IN ('exact','TEMP_DAY_APPROX')),
  error REAL, absolute_error REAL, squared_error REAL, crps REAL, crps_levels TEXT, pit REAL,
  in80 INTEGER, in90 INTEGER, event_outcomes_json TEXT,           -- {threshold: [p, o]}
  metric_code_version TEXT NOT NULL, matcher_version TEXT NOT NULL, created_utc TEXT NOT NULL,
  UNIQUE (forecast_value_id, reference_source, observation_revision, metric_code_version));

CREATE TABLE verification_status_history (                     -- append-only; current status = latest row
  id INTEGER PRIMARY KEY, forecast_value_id INTEGER NOT NULL, reference_source TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('awaiting_observation','observation_received','qc_pending',
                                         'verified','rejected','revised_observation_available')),
  reason TEXT, verification_id INTEGER REFERENCES forecast_verification(id), at_utc TEXT NOT NULL);
```

### 6.2 Allowed transitions (anything else raises)

```
awaiting_observation ──(obs arrives)──▶ observation_received ──▶ qc_pending ──┬─(passed)──▶ verified
        │                                                                     └─(failed)──▶ rejected
        └─(deadline passed, no obs)──▶ rejected [reason = no_observation]
verified ──(new revision of that obs)──▶ revised_observation_available ──▶ qc_pending ──▶ verified | rejected
rejected ──(new revision arrives)──▶ revised_observation_available ──▶ qc_pending ──▶ …
```

**Deadlines** (after which `rejected` with reason `no_observation`, so the record stops counting as pending):

| Source | Deadline |
|---|---|
| SYNOP | 10 days |
| IMERG Late | 3 days |
| ERA5T | 20 days |
| IMD gridded | 24 months |

A `rejected` record is never scored, and nothing is ever imputed.

---

## 7. Metrics

### 7.1 Per record

- error = forecast − observation (median for distributions); absolute and squared error.
- CRPS:
  - from the 19 stored quantiles with `research.metrics.qs_crps`, the same function as the research (`research/metrics.py:7-12`);
  - for served rows with μ and σ, also the exact CRPS from the distribution.
- Each record stores `crps_levels`, because `served.json` uses 99 levels and `metrics.json` 19, and they must never be compared (memory note; `served.py:35`).
- PIT: the distribution's CDF at the observation (rain: randomised at 0 mm, as `served.py:75`).
- Interval hits at 80% and 90%.
- Event pairs (p, o) for every threshold in `backend/nwp_advisory.py:25-27`.

### 7.2 Aggregates (`model_performance_daily`)

Grouping: valid date × `model_version` × `reference_source` × variable × window × `lead_day` (both definitions) × location × season.

| Variable | Metrics |
|---|---|
| Temperature | n, MAE, RMSE, bias, correlation, error quantiles (5, 25, 50, 75, 95%), CRPS, PIT histogram (10 bins) |
| Rain | n, MAE, RMSE, bias. For every threshold: POD, FAR, CSI, frequency bias at the decision probability (P ≥ 0.5), Brier score, BSS against station climatology (`served.py:131-147`). CRPS; reliability (10 bins with counts) |
| Probabilistic, all variables | CRPS, pinball loss per quantile, 80% and 90% coverage (PICP), coverage for each of the 19 quantiles, mean 80% width (sharpness) |
| Decisions | go / check / avoid per job from the served distribution (`backend/decisions.py`): `go_ok`, `wait_spoiled`, relative value, as `served.json` `decisions` (`served.py:195-233`) |

**Seasons** (IMD convention, used throughout): winter (January–February), pre-monsoon (March–May), south-west monsoon (June–September), north-east monsoon (October–December).

**Paired model comparisons** (N §5):

- the daily mean difference of a score between two models on identical (location, lead, window) rows;
- Diebold–Mariano test with Newey–West variance, lag 7 (`research/metrics.py:78-87`);
- moving-block bootstrap 95% CI, block 7 (`metrics.py:68-75`);
- Holm correction across the family of comparisons shown together (`research/paper_tables.py:146-154`).

---

## 8. Spatial and temporal verification

**Spatial**

- **Stations:** exact point verification at 3 sites (Palakkad, Thrissur, Coimbatore; `research/config.py:29-31`).
- **Locations:** all 14 locations against reanalysis (ERA5), always labelled `reanalysis`.
- **Gridded** (after IMD publishes, and from the district grid archive in L §2.4):
  - the fraction of IMD 0.25° cells in the district with ≥ 35.5 mm against the forecast fraction (fractions skill score);
  - this answers "was the heavy rain in the district at all?", which a point can't.

**Temporal:** by lead day (both definitions), cycle (00 and 12 UTC), month, season and rolling 30 and 90 days; plus the same season in 2024–2026 from the research record, so seasonal change is not mistaken for degradation (O §3).

---

## 9. Revisions

1. A changed SYNOP text for the same station and time, a final ERA5 replacing ERA5T, or a re-released IMD file creates a **new observation row** (`revision + 1`, `supersedes_id`). The old row stays.
2. Every `verified` record that used the old revision moves to `revised_observation_available`, is re-scored, and gets a **new** `forecast_verification` row carrying the new `observation_revision`. The old row is kept.
3. `model_performance_daily` for affected dates is recomputed and stored with a new `computed_utc` and `inputs_hash`. The dashboard shows the latest; history is kept (rule 14).
4. Each metric records which observation revision it used (`forecast_verification.observation_revision`).

---

## 10. Tests

In `research/verify/tests/` **[new]**; detail in P WP3–WP4.

| ID | Test |
|---|---|
| M-T1 | Window arithmetic: synthetic hourly series → `RAIN_0830`, `TMAX_SYNOP12`, `TMIN_SYNOP03` and IST-day values equal hand-computed ones, including the 03 and 12 UTC boundaries; extends `fetch._check_rain0830` (`research/fetch.py:143-151`) |
| M-T2 | Lead and cut-off: a run initialised after the window start is never eligible; `lead_hours` is computed from initialisation, never from retrieval |
| M-T3 | Different window codes or bounds can't be joined: the matcher raises |
| M-T4 | Unit gate: knots, km/h and m/s round-trip; an unknown unit raises |
| M-T5 | Status machine: every allowed transition passes, every other one raises; the deadline gives `rejected (no_observation)`; no record without an observation is scored |
| M-T6 | Revision: re-scoring keeps the old record, and the new one carries `observation_revision = 2` |
| M-T7 | Time zones: IST ↔ UTC at day boundaries; Open-Meteo GMT responses have `utc_offset_seconds = 0` |
| M-T8 | Consistency with the research: on frozen data, the engine reproduces the station CRPS of the served forecast in `served.json` (same rows, 99 levels) within 1e-6 |
