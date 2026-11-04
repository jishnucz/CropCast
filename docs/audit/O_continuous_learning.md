# O. Continuous learning under control: versioned data, evidence-based retraining, a promotion gate, drift alerts and rollback

Design only. Current-state evidence is in [Q](Q_current_state_audit.md): a production model can change without a comparison (risk 1), and published results drift (risk 5). This document replaces automatic deployment with explicit, gated promotion.

## Contents

1. Dataset versioning
2. Daily data preparation
3. Retraining strategy
4. Champion and challenger
5. Model registry, traceability and rollback
6. Drift detection

---

## 1. Dataset versioning

### 1.1 Three kinds of dataset, kept apart

| Kind | ID pattern | Contents | Mutable? |
|---|---|---|---|
| **Frozen published** | `paper_v1` | Everything behind the paper as of 2026-11-04. Listed below | **Never.** A new paper version is `paper_v2` |
| **Operational** | `ops_YYYYMMDD` | Verified records from the archive (L): `as_issued` from 2026-11-03 and `backfilled` from 2026-04-02, each row keeping its class | Each snapshot is immutable; new snapshots are added |
| **Derived training set** | `train_<purpose>_<date>` | A query over frozen and operational data. Definition: sources, archive classes, date range, features (with `feature_version`), target, QC filter | Immutable; defined by its manifest hash |

**What `paper_v1` contains:**

- `research/data/pairs.csv.gz` (81,214 rows, 2024-03-01 to 2026-10-28);
- `climatology.csv.gz`, `kau_bulletin_forecasts.csv`;
- the raw-file list with hashes (`research/data/raw/*.csv`, `*.grd`, `stn_hist/*`, `oof_*.npz`);
- the **closed** definitions:
  - CV: two-month blocks with a 7-day buffer (`research/evaluate.py:133-139`);
  - hold-out: **2026-01-01 ≤ date ≤ 2026-10-28** (today it is open-ended, `evaluate.py:394`);
  - rolling-origin quarters (`evaluate.py:369-391`);
  - the LightGBM tuning split (`research/results/tuning.json`).

**Where it lives:**

- `research/datasets/paper_v1/manifest.json` **[new]**: SHA-256 of every file, row counts, date ranges, code commit, fold and hold-out definitions.
- The large files stay where they are, read-only and verified by hash.
- Results are copied to `research/results/frozen/paper_v1/` **[new]**.

**How the scripts change**

- **[modify]** `research/evaluate.py`, `served.py`, `rain_truth.py`, `experiments.py`, `paper_tables.py`: take `--dataset <id>` (default `paper_v1` for paper outputs) and `--out research/results/runs/<run_id>/`.
- **[modify]** `research/update.py` `full()`: writes to `runs/` only, never to `frozen/`. This stops the automatic monthly rewrite of the paper's numbers (Q risk 5).

### 1.2 Leakage rules (enforced by tests in P WP7)

1. **Closed date ranges.** Every evaluation has them; train and test never share a (location, valid date), and the gap between the last training date and the first test date is ≥ 7 days. The same buffer as the CV (`evaluate.py:138`).
2. **Features from the past only.** Features are built with `as_of = init_time`: only NWP from that run, static location data, and climatology from 1991–2020 (`evaluate.py:31-36`). No observation is a feature today, and the builder refuses one.
3. **Calibration maps are out of sample too.** A station PIT map used in an evaluation is fitted only on PITs from before the test period. `served.py:307-311` already does this for the 2026 hold-out; the CV LOSO map does not (Q risk 5), and `paper_v2` should use time-respecting maps.
4. **Classes stay separate.** `as_issued` inputs (stitched Forecast API runs, S6) and `reconstruction` inputs (Previous Runs offsets, S1) are generated differently. Training on both is a research question (§3.4); until it is answered, a training set uses one input class, recorded in its manifest.

---

## 2. Daily data preparation

The order of the nightly job (L §7 and M §5 give the rules):

1. Collect new forecast runs (`archive.*`).
2. Collect new observations (`obs.*`).
3. Validate timestamps: UTC, `utc_offset_seconds = 0`, run identity.
4. Convert units to canonical units.
5. Check completeness (24 h per derived day) and missing values.
6. Remove duplicates (unique keys; the same hash is a no-op).
7. Range checks (M §5).
8. Apply observation QC flags.
9. Match (M §3).
10. Create verification records.
11. Record every rejected or incomplete record with a reason.

Output: `data_quality_reports` for the date, rendered on the dashboard status strip (N §2).

**Eligible for a training set:** verification records with status `verified`, observation `qc_status = passed`, and the forecast `qc_flags` empty.

---

## 3. Retraining strategy

### 3.1 What the repository shows

| Evidence | Result | Source |
|---|---|---|
| Blocked CV (train on all other two-month blocks), stations, EMOS | Tmax CRPS 1.193, Tmin 0.615 | `research/results/paper_tables.md:12, 20` |
| **Static** model: trained to 2025-12-31, applied to 2026-01-01 … 10-28 (10 months), stations, EMOS | Tmax CRPS 1.174, Tmin 0.649; served calibrated Tmax 0.854, 80% coverage 0.76 | `paper_tables.md:42, 50`; `served.json` `holdout_2026_calibrated` |
| **Quarterly expanding** retraining, 2025-01-01 … 2026-10-28, stations | EMOS Tmax 1.118, Tmin 0.688 (ERA5 climatology 0.685) | `metrics.json` `rolling_origin.vs_station` |
| **Weekly** retraining (the former automatic `REFIT_DAYS = 7`) | Run on 4 November 2026: see §3.3 results. Weekly refits made Tmax **worse** | `research/results/runs/cadence.json` |

**What this shows**

- The three rows cover **different periods**, so they cannot be ranked against each other.
- The 10-month static run shows no sign of decay. Its 2026 CRPS is in the same range as the CV.
- Nothing in the repository supports refitting every 7 data days. The weekly refit is a convenience setting, not an evidence-based one, and it currently deploys without a gate (Q risk 1).

### 3.2 Options compared

| Strategy | Suits | Why |
|---|---|---|
| Daily | Nothing here | EMOS has a few parameters per model subset, fitted on about 80,000 rows. A day adds about 84 rows (14 locations × 6 leads), about 0.1%, so the fit changes by noise only. Deep models would chase noise. |
| Weekly (current) | Not justified | Same argument with about 0.7% new data; no evidence (§3.1) |
| Monthly or quarterly, expanding window | **EMOS: the default candidate cadence** | The rolling-origin test already uses quarterly expanding retraining "as in operation" (`metrics.json` `rolling_origin.note`); cheap (seconds) |
| Seasonal (before the south-west monsoon, May; before the north-east monsoon, September) | **EMOS**, if the experiment in §3.3 favours it | Aligns with Virippu and Mundakan decisions; one gate a season fits the owner's workload |
| Rolling (sliding) window, e.g. last 365 days | Research challenger for EMOS | Tracks NWP model upgrades (e.g. IFS Cycle 50R1 from 2026-05-12, S4) at the cost of less data |
| Seasonally varying EMOS (fit on ±45 days around the target day of year, across years) | Research challenger | Standard EMOS practice; lets bias and spread vary by season. With 2.7 years there are only 2–3 instances of each window, so it needs the experiment |
| Performance-triggered | Supplement only | A red drift alert (§6) starts a candidate run. It never deploys by itself |
| Incremental or online learning | **Not suitable** | EMOS refits in seconds. Online updates of QRNN or Transformer with tiny daily batches risk instability, without an evaluation point |
| Deep models (QRNN, Transformer, LightGBM) | **Shadow only**; retrain at most twice a year | Not better than EMOS at the stations (`paper_tables.md:11-31`); separating them operationally needs years (Q risk 9) |

### 3.3 The experiment that settles cadence

To run after approval. Cheap: EMOS only, minutes.

1. **Test period:** `paper_v1` hold-out 2026-01-01 … 2026-10-28, stations, 08:30 rain, 99-level CRPS as `served.json`.
2. **Arms**, each trained only on data before each forecast date minus 7 days:
   - static (trained to 2025-12-24);
   - quarterly expanding;
   - monthly expanding;
   - weekly expanding;
   - sliding 365 days;
   - seasonal ±45-day EMOS.
3. **Comparison:** paired daily CRPS differences against the static arm; DM with Newey–West lag 7 and block-bootstrap CI; Holm across arms.
4. **Also compare:** extreme-rain Brier (≥ 35.5 and ≥ 64.5 mm) and 80% coverage.
5. **Results** (run on 4 November 2026 on `paper_v1`; uncalibrated EMOS; 99-level CRPS at the three stations; difference against static with 95% CI and Holm p; `research/results/runs/cadence.json`):

   | Arm | Tmax CRPS | minus static | Tmin CRPS | minus static |
   |---|---|---|---|---|
   | Static (trained to 2025-12-24) | 1.132 | — | 0.629 | — |
   | Quarterly expanding | 1.178 | +0.046 (+0.035, +0.058), p < 0.001 | 0.628 | −0.001, p = 0.91 |
   | Monthly expanding | 1.182 | +0.051, p < 0.001 | 0.626 | −0.003, p = 0.31 |
   | Weekly expanding | 1.183 | +0.051, p < 0.001 | 0.626 | −0.003, p = 0.58 |
   | Sliding 365 days | 1.337 | +0.207, p < 0.001 | **0.600** | **−0.029** (−0.039, −0.018), p < 0.001 |
   | Seasonal ±45 days | 1.171 | +0.040, p = 0.001 | 0.632 | +0.003, p = 0.91 |

   **What it shows:**
   - For Tmax, **every** refit during 2026 was significantly worse at the stations than keeping the model trained to 2025. The temperature model learns ERA5 at 14 points, so new ERA5 data can pull it away from the stations; an ECMWF upgrade inside the period (IFS Cycle 50R1, May 2026, S4) is a possible contributor. This is not tested here.
   - For Tmin, only the 365-day sliding window helped.
   - The former automatic weekly refit would have degraded the daytime-high forecast farmers see.
   - These are uncalibrated EMOS numbers; the served pack adds the station PIT map, so a candidate must be judged as the full served pack (the gate in §4).

6. **Decision rule:**
   - adopt the cheapest cadence that is non-inferior to the best arm (margins in §4.3);
   - if no arm differs, choose **quarterly** for simplicity, with seasonal timing.
   - **Applied to the results:** keep the static Tmax model; test a 365-day sliding-window Tmin as a gated challenger. No automatic cadence is safe; every refit goes through the gate.

### 3.4 Adding operational data to training

**What is added.** Verified `as_issued` and `backfilled` records are added as their own class. Because their inputs come from a different process (stitched live runs) than the reconstruction (§1.2 rule 4), the first challenger that uses them is evaluated twice:

- trained on reconstruction only;
- trained on reconstruction plus operational data, with `archive_class` as an indicator.

Operational data enters the default training set only if the second is non-inferior.

**When.** With about 84 new rows a day, operational data is a meaningful share of training only after 1–2 years.

---

## 4. Champion and challenger

### 4.1 Roles

- **Champion:** the model version in `backend/nwp_models/production.json` **[new]** (§5).
- **Challenger:** any new artifact. A refit, new method, new features, a new NWP subset or a new calibration map are all challengers; nothing is exempt.

### 4.2 Two gate types

| Gate | Applies to | Evaluation data | Why |
|---|---|---|---|
| **A: method change** | New family or features or hyperparameters, a calibration change, a different NWP subset | **Both configurations retrained identically** on the same window and scored on the same untouched later period: rolling-origin on `paper_v1` plus the latest operational snapshot. Plus at least 90 days of the challenger running in shadow, as issued, for protected-category checks | Only a long record can resolve method differences (Q risk 9); comparing a champion artifact trained on more data with a challenger trained on less would be unfair |
| **B: refit of the champion's configuration** | Same method and configuration with more data (the quarterly or seasonal refit) | The last 182 days of verified as-issued inputs **after** both models' training cut-off + 7 days. Where the refit's training includes those days, a hold-back is used: the refit is trained without the last 182 + 7 days for the gate, then retrained on everything for deployment, and must reproduce the gated version's forecasts on a fixed check set within tolerance (§4.3) | Similar models give tiny difference variances, so the test is quick (EMOS − MOS: σ_LR = 0.02 °C; `power_analysis.json`) |

The station PIT maps are **refitted with every refit** on out-of-sample PITs of the new EMOS. This fixes today's copying of stale maps (`research/served.py:380-382`).

### 4.3 Proposed promotion criteria (default values for review)

File: `research/promotion_criteria.yaml` **[new]**. It is versioned in git, and the training run records its hash. The gate refuses to evaluate a candidate whose training started **before** the criteria file's commit was made. The criteria must exist first; this is rule 7 of the brief.

```yaml
version: 1
evaluation:
  reference: [station_direct, rain_gauge]          # IMD SYNOP 43335, 43357, 43321; never reanalysis
  archive_class: [as_issued, backfilled]           # Gate A may add reconstruction (rolling origin on paper_v1)
  buffer_days: 7
  min_days: 90                                     # Gate B; Gate A uses the full rolling-origin record
  test: {paired: diebold_mariano, nw_lag: 7, bootstrap_block: 7, ci: 0.95, multiple: holm}
primary_noninferiority:                            # upper 95% CI bound of mean daily CRPS(challenger − champion)
  tmax:   {margin: 0.03}   # °C
  tmin:   {margin: 0.02}   # °C
  precip: {margin: 0.10}   # mm, 08:30 window
require_superiority: "Holm p < 0.05 on >= 1 primary variable, unless reason_code in [provider_change, data_fix, scheduled_refit]"
protected_cells:                                   # reject if significantly worse (Holm p < 0.05) in any cell
  by: [variable, lead_group, station, season]
  lead_groups: [[1, 2], [3, 4], [5, 6]]
  seasons: [winter, pre_monsoon, sw_monsoon, ne_monsoon]
  min_days_per_cell: 60                            # smaller cells: reported, not gated
calibration:
  coverage80: {band: [0.75, 0.85], max_drop: 0.03} # tmax, tmin at stations (served product)
extremes:
  brier_rain_35_5:  {max_increase: 0.002, min_events: 20}
  brier_rain_64_5:  {max_increase: 0.001, min_events: 10}
  hits_rain_64_5_at_p50: {must_not_decrease: true}
  bss_heat_35: {max_decrease: 0.02}
decisions:                                         # backend/decisions.py rule, as served.json "decisions"
  go_ok: {max_decrease: 0.01}                      # every job
  relative_value: {max_decrease: 0.02}             # every job
refit_reproduction:                                # Gate B: deployed refit against the gated hold-back version, fixed check set
  max_mean_abs_diff_mu: {tmax: 0.10, tmin: 0.10, precip: 0.30}
  sigma_ratio: [0.9, 1.1]
on_insufficient_data: reject                       # the champion stays
```

**Why each value:**

- **Margins: Tmax 0.03 °C, Tmin 0.02 °C, rain 0.10 mm.**
  - About 2.5% of the current station CRPS: 1.19 °C (`paper_tables.md:12`), 0.62 °C (`paper_tables.md:20`) and 3.78 mm (served rain, `served.json` `variables.precip.cv_raw`).
  - About the 95% CI half-width achievable with three years of daily differences between dissimilar models: 1.96 × σ_LR / √950 ≈ 0.03 °C (Tmax, σ_LR 0.50), 0.015 °C (Tmin, 0.24) and 0.08 mm (rain, 1.25) (`power_analysis.json`).
  - Tighter margins couldn't be tested. Looser ones would admit a LightGBM-sized loss (0.049 °C).
- **Superiority rule.** It stops change for its own sake. Scheduled refits, data fixes and forced provider changes only need non-inferiority.
- **Protected cells.** These enforce rule 12: lower overall error must not hide a loss in a season, lead or station. Only cells with ≥ 60 days are gated.
- **Coverage band 0.75–0.85.** Today's served Tmax is 0.757 and Tmin 0.781 (`served.json`). A drop of more than 0.03 is about twice the binomial SE at n ≈ 1,000 effective pairs.
- **Extreme-rain limits.**
  - The served rain's station Brier scores are 0.0376 for ≥ 35.5 mm (816 events) and 0.0136 for ≥ 64.5 mm (264 events) (`served.json` `variables.precip.cv_raw.events`).
  - The limits (+0.002 and +0.001) are about 5% and 7% of those.
  - There must be no fewer hits, because the official forecast caught none of 45 heavy-rain events and CropCast 6 (`paper_tables.md`; `docs/paper/likely_questions_and_answers.md` §5).
- **Decision limits.** The farmer-facing track record ("9 of 10 spray days stayed dry", `served.json` `decisions.spray.go_ok` 0.907) must not quietly worsen.

### 4.4 Procedure

1. `python -m research.registry train --config <name>` **[new]**: trains, records the dataset ID, criteria hash and commit, and registers the artifact as `candidate`. It never touches production.
2. `python -m research.registry evaluate <version>` **[new]**: runs the gate, writes an `evaluation_runs` record and a report under `research/results/runs/<id>/`, and sets `passed` or `rejected` with the reasons.
3. `python -m research.registry promote <version> --reason "<text>"` **[new]**:
   - allowed only for `passed` versions;
   - writes the new pointer to `production.json` atomically and appends to `promotion_log.jsonl`;
   - the backend reloads and the owner is notified.
4. **There is no automatic promotion path.** `research.update` may train and evaluate candidates on schedule; promotion stays a human command (rule 13).

---

## 5. Model registry, traceability and rollback

### 5.1 Registry

A `model_registry` table (SQLite, L §10), plus a directory `backend/nwp_models/registry/<version>/` **[new]** with the artifacts and a `manifest.json`.

| Field | Content |
|---|---|
| `version` | e.g. `served-emos-2026.11.04-a1b2c3` |
| `model_name`, `family`, `config_name` | e.g. `served`, `emos+pit`, `emos_all_subsets` |
| `training_dataset_id`, `training_period` | e.g. `paper_v1`, 2024-03-01..2026-10-28 |
| `features`, `feature_version`, `hyperparameters_json` | From the training code |
| `validation_results`, `test_results` | Links to `evaluation_runs` |
| `training_started_utc`, `training_seconds` | — |
| `code_commit`, `code_dirty` | `git rev-parse HEAD`; a dirty tree is refused for promotion |
| `artifact_paths`, `artifact_sha256` | Every file (pickle, PIT maps, climatology, locations) |
| `status` | `candidate` → `passed` or `rejected` → `champion` → `retired` |
| `criteria_version`, `criteria_sha256` | From `promotion_criteria.yaml` |
| `previous_champion` | For rollback |

### 5.2 How the backend loads models

**Today:** whatever `meta.json` says, whenever its mtime changes (`backend/nwp_advisory.py:53-97`).

**Proposed (**[modify]** `_load()`):**

- read `production.json`;
- verify every artifact's SHA-256 against the registry manifest;
- load only then.

**If verification fails,** keep serving the model already in memory and raise a red alert. Research scripts writing `meta.json` or pickles then cannot change production.

### 5.3 Traceability of every served forecast

Each served forecast row (`forecast_runs` with `served = 1`, L §10) stores:

- `model_version`;
- `code_commit`;
- `input_run_ids` (the archived NWP responses);
- the request parameters.

**Today's live log** supports only the method names, `trained_through` and the daily raw NWP per model (Q risk 8). It has no artifact identity, commit, initialisation time or retrieval time. The 2026-11-04 production changes can't be attributed to exact artifacts.

### 5.4 Rollback

One documented command:

```
python -m research.registry rollback --to <version> --reason "<text>"
```

- It points `production.json` at the previous champion, whose artifacts are never deleted.
- It logs the change and notifies the owner.
- The backend reloads within one request.
- **Test:** rollback round-trips and the forecast equals the old version's output on a fixed input (P WP8).

---

## 6. Drift detection

Computed nightly after aggregation (N). Thresholds are proposals for review.

| Drift | Signal | Threshold | Level |
|---|---|---|---|
| Missing model | An upstream model absent at issue (`models_missing`, `backend/nwp_advisory.py:584-585`) | In > 1 of the last 3 issues | Amber (the fallback subsets work: `served.json` `fallback_crps`) |
| Provider change | Returned grid-cell centre or elevation changes; Open-Meteo announces an upstream cycle change (e.g. IFS Cycle 50R1 from 2026-05-12, S4); response schema change | Any | Amber, plus a chart annotation |
| Forecast-input distribution | For each model, variable and lead: the mean of the last 30 days against the same calendar window in the 2024–2026 reconstruction, in units of that window's SD | > 1.0 SD for 14 consecutive days, or KS > 0.3 | Amber |
| Observation pipeline | No 03 UTC SYNOP for a station for 3 days; decoding failures > 5%; station metadata change | As stated | Amber; station change Red |
| Bias | CUSUM of daily station error per variable and lead group, with k = 0.5σ and h = 5σ (σ = research SD of daily error for that season and lead) | h crossed | Red |
| Skill, separated from season | Rolling 60-day CRPSS against **station climatology** compared with the research CRPSS for the **same season** (`served.json` `by_season`) | Below it by > 2 bootstrap SE, with ≥ 60 days | Red; starts a candidate run (§3.2) |
| Calibration | Rolling 60-day 80% coverage at the stations | Outside 0.70–0.90 with ≥ 100 pairs | Red |
| Extreme rain | Each observed ≥ 64.5 mm day with P(≥ 64.5) < 0.1 at lead 1 | Every case | Amber, listed in N's extremes table |

**Separating seasonal change from degradation.** Two rules do it:

1. compare against the same season in the research record, not against the annual mean;
2. use skill against climatology, which moves with the season, rather than raw MAE.

**Delivery and ownership:**

- **Channels:** an `alerts` table, the dashboard status strip, and a daily push to the owner's own Web Push subscription (reusing `backend/push.py`), with email as a fallback.
- **Who acts:** the project owner. Each alert type has a runbook line in `docs/operations/runbook.md` **[new]**: what to check and whether to start a candidate.
- **Station questions** go to IMD or KAU through the owner.
