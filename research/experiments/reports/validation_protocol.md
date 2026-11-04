# Validation Protocol

**Date:** 2026-10-30, updated 2026-11-03  
**Purpose:** Document the experimental validation framework

---

## 1. Cross-Validation Design

### 1.1 Blocked Cross-Validation

**Method:** Two-month rolling blocks with 7-day buffer

**Implementation:** `research/evaluate.py`, `folds()` function

```
Block structure:
| Block 1 (Jan-Feb) | Buffer | Block 2 (Mar-Apr) | Buffer | ...
```

**Properties:**
- ~16 folds over 32 months (2024-03 onward)
- Each fold: ~9% test, ~91% train (minus buffer)
- 7-day buffer prevents temporal leakage
- All seasons appear in test data

### 1.2 Hyperparameter Tuning

**Method:** Inner split on 2025 data only

**Split:**
- Train: 2025-01-01 to 2025-09-23
- Validate: 2025-10-01 to 2025-12-31
- 7-day buffer

**Selected:** "strong" configuration
- n_estimators: 400
- learning_rate: 0.02
- num_leaves: 4
- min_child_samples: 800

---

## 2. Evaluation Metrics

### 2.1 Continuous Forecasts

| Metric | Formula | Interpretation |
|--------|---------|----------------|
| CRPS | ∫(F(x) - 1[y≤x])² dx | Expected quantile loss (lower better) |
| CRPSS | 1 - CRPS/CRPS_clim | Skill vs climatology (higher better) |
| MAE | mean(\|median - obs\|) | Median forecast error |
| RMSE | sqrt(mean((median - obs)²)) | Quadratic error |
| Bias | mean(median - obs) | Systematic over/under |
| Coverage90 | P(obs in [q05, q95]) | Should be ~90% |

### 2.2 Event Forecasts

| Metric | Formula | Interpretation |
|--------|---------|----------------|
| Brier Score | mean((p - o)²) | Probability error (lower better) |
| BSS | 1 - BS/BS_clim | Skill vs climatology |
| ROC AUC | Area under ROC curve | Discrimination (0.5 = random) |
| POD | hits / (hits + misses) | Detection rate |
| FAR | false alarms / warnings | False alarm ratio |
| CSI | hits / (hits + misses + FA) | Critical success index |

### 2.3 Statistical Significance

**Method:** Diebold-Mariano test with block bootstrap

**Implementation:**
1. Compute daily mean CRPS/Brier difference
2. Block bootstrap (1000 resamples, 30-day blocks)
3. 95% confidence interval
4. Two-sided DM test

**Significance criteria:**
- p < 0.05 for standard claims
- CI fully negative/positive for strong claims

---

## 3. Multiple Truth Sources

### 3.1 Primary: ERA5

- Source: Open-Meteo archive API
- Resolution: 0.25° × 0.25°
- Variables: Tmax, Tmin, precipitation
- Period: 1991-present

**Limitations:**
- Reanalysis, not direct observations
- May have systematic biases
- Same grid as some NWP models

### 3.2 Secondary: NASA POWER

- Source: NASA POWER API
- Resolution: 0.5° × 0.5°
- Variables: Temperature, precipitation
- Period: 1981-present

**Use:** Robustness check for temperature

### 3.3 IMD Gridded Rainfall

- Source: IMD 0.25° gauge-based gridded product (imdpune.gov.in), published a year after it ends
- Variables: Precipitation only
- Period: 2024–2025

**Use:** Training target for the deployed rain model (`config.RAIN_TARGET`) and rain verification

### 3.4 Independent: IMD synoptic station Palakkad (WMO 43335)

- Source: FM-12 SYNOP reports in the NOAA ISD archive
- Variables: Tmax (17:30 IST), Tmin (08:30 IST), 24 h rain to 08:30 IST (assigned to the previous day)
- Period: 2024-01 to 2025-08-24 (NOAA's India feed ends there)

**Use:** Point verification independent of ERA5 (`vs_station` in metrics.json, `hazards_vs_station`)

---

## 4. Model Selection Procedure

### 4.1 Variable-Level Selection

For each variable (Tmax, Tmin, Rain):
1. Compare all methods on CV CRPS
2. Run Diebold-Mariano test vs runner-up
3. Select lowest CRPS if significantly better (p < 0.05)
4. Otherwise note as "not significantly different"

### 4.2 Hazard-Level Selection (Updated)

For each hazard event:
1. Compare ALL methods: raw_ens, qrnn_quantiles, mos_quantiles, logistic, lgbm_clf
2. Select highest BSS method
3. Note significance vs qrnn_quantiles

**Deployment:**
- If best is raw_ens: Use raw NWP quantiles at inference
- If best is qrnn_quantiles: Use QRNN quantiles
- If best is mos_quantiles: MOS quantile probabilities
- If best is direct model: Load trained model

---

## 5. Chronological Holdout

### 5.1 Design

- Train: 2025 only (all data)
- Test: 2026 only (out-of-sample)
- No cross-validation

### 5.2 Purpose

Tests generalization to truly future data, not just held-out blocks from same period.

**Results:** Reported in metrics.json under `chronological_2026`

---

## 6. Reproducibility Requirements

### 6.1 Data Artifacts

| Artifact | Location | Hash Verified |
|----------|----------|---------------|
| pairs.csv.gz | research/data/ | Yes |
| climatology.csv.gz | research/data/ | Yes |
| tmax.pickle | backend/nwp_models/ | Yes |
| tmin.pickle | backend/nwp_models/ | Yes |
| precip.pickle | backend/nwp_models/ | Yes |
| events.pickle | backend/nwp_models/ | Yes |

### 6.2 Configuration Files

- `research/results/tuning.json`: Hyperparameters
- `backend/nwp_models/meta.json`: Deployment config

### 6.3 Random Seeds

- LightGBM: deterministic (n_jobs=1)
- PyTorch: Not seeded (minor variation expected)
- Bootstrap: numpy default_rng()

---

## 7. Known Limitations

1. **Spatial pseudo-replication:** 12 locations share 9 ERA5 cells
2. **Temporal length:** 32 months limits rare-event confidence
3. **One station:** Palakkad only, ending 2025-08-24
4. **Single district:** Palakkad only, no spatial generalization test
5. **Fixed calendar:** Generic 110-day variety assumed
