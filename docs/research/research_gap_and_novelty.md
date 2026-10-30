# Research Gap and Novelty Assessment

**Date:** 2026-10-30  
**Purpose:** Evaluate what is genuinely novel and what has been done before

---

## 1. Executive Summary

CropCast makes contributions in:
1. **Multi-model NWP post-processing for tropical agriculture** (moderate novelty)
2. **Crop-stage-specific hazard probability estimation** (incremental novelty)
3. **Deployment as a farmer-facing application** (practical contribution)

The work is **publishable** in agricultural informatics or applied meteorology venues, but novelty claims must be tempered by acknowledging extensive prior work in NWP post-processing.

---

## 2. Literature Context

### 2.1 NWP Post-Processing (General)

Post-processing of NWP forecasts is a well-established field:

| Method | Key References | CropCast Relation |
|--------|----------------|-------------------|
| Model Output Statistics (MOS) | Glahn & Lowry 1972 | Implemented as baseline |
| Ensemble calibration | Gneiting et al. 2005 | Quantile approach |
| Machine learning post-processing | Rasp & Lerch 2018 | LightGBM, neural methods |
| Quantile regression forests | Taillardat et al. 2016 | Similar to LightGBM-Q |
| Neural network post-processing | McGovern et al. 2017+ | QRNN, Transformer |

**Gap:** Most studies are for temperate mid-latitude regions (Europe, USA). Tropical monsoon applications are less common.

### 2.2 Agricultural Weather Forecasting

| Application | Key References | CropCast Relation |
|-------------|----------------|-------------------|
| Crop model-weather coupling | Jones et al. (DSSAT) | Not used (no crop model) |
| Agricultural decision support | McCown et al. 1996 (APSIM) | Similar goals |
| Weather-based pest forecasting | Magarey et al. 2005 | Not implemented |
| Irrigation scheduling | Allen et al. 1998 (FAO-56) | Water balance implemented |

**Gap:** Probabilistic stage-specific weather hazard systems for rice are rare.

### 2.3 Indian Agricultural Weather Systems

| System | What It Does | CropCast Difference |
|--------|--------------|---------------------|
| IMD Agromet | District-level advisories | Not ML-based |
| Meghdoot (ICAR-IMD) | SMS/app advisories | Rule-based, not probabilistic |
| mKisan | Farmer advisories | Centralized, not location-specific |
| AIDA (ICRISAT) | Crop predictions | Satellite + weather, not NWP post-processing |

**Gap:** ML post-processing of multi-model NWP for Indian agriculture is limited in published literature.

### 2.4 Kerala/Palakkad Specific

Limited published research on:
- NWP verification for Kerala monsoon
- Rice-specific hazard thresholds for Kerala
- Farmer decision support for Palakkad

This represents a **geographic novelty**.

---

## 3. Novelty Assessment

### 3.1 What Is Novel

| Claim | Novelty Level | Justification |
|-------|---------------|---------------|
| Multi-model NWP post-processing for Kerala | Moderate | Not published for this region |
| QRNN for tropical agricultural forecasts | Moderate | Method exists, application new |
| Stage-specific hazard probabilities | Incremental | Combines known elements |
| Quantile floor problem + direct models | Incremental | Addresses known limitation |
| Live app deployment | Practical | Engineering, not research novelty |

### 3.2 What Is NOT Novel

| Element | Prior Work |
|---------|-----------|
| Quantile regression neural networks | Cannon 2011, Taillardat et al. |
| LightGBM for weather | Widely used |
| CRPS as verification metric | Standard since 2000s |
| Rice heat thresholds | Jagadish et al. 2007 |
| FAO-56 water balance | Allen et al. 1998 |

### 3.3 Honest Novelty Statement

> "We apply established NWP post-processing methods to the underexplored domain of rice cultivation in Kerala, India. While the individual methods are not new, their combination into a crop-stage-aware probabilistic warning system for a tropical monsoon district represents a novel application. We also identify and address the quantile floor limitation that degrades rare-event predictions."

---

## 4. Research Questions

### 4.1 Primary Question (Stated)

> "Does ML post-processing of NWP forecasts improve the skill and decision value of crop-stage hazard alerts at lead times of 1–6 days?"

**Assessment:** This is a valid research question. The project answers the "skill" part; "decision value" is only partially addressed.

### 4.2 Supporting Questions

1. How does multi-model NWP post-processing compare to single-model and raw ensemble approaches?
   - **Answered:** Yes, in metrics.json

2. Which post-processing method is best for temperature vs rainfall?
   - **Answered:** QRNN for temperature, contested for rain

3. How do probabilities derived from quantiles compare to direct event models?
   - **Answered:** Yes, in experiments.json

4. Do improvements transfer from ERA5 to independent references?
   - **Partially answered:** NASA POWER (limited), IMD rain (yes)

### 4.3 Unanswered Questions

1. Do improvements transfer to station observations?
   - **Not answered:** No IMD station data used

2. Does the system improve farmer decisions?
   - **Not answered:** No farmer testing

3. Are the agricultural thresholds appropriate for Palakkad?
   - **Not validated:** Literature-based

---

## 5. Comparison with Meghdoot/mKisan

### 5.1 Essential Comparison (Not Done)

Before claiming CropCast is useful, we should compare its forecasts/advice to:
- Meghdoot district agromet advisories
- mKisan SMS content
- IMD district forecasts

This comparison is **missing** and weakens the novelty claim.

### 5.2 How to Conduct

1. Collect Meghdoot advisories for Palakkad (available online)
2. Compare timing and content of warnings
3. Score both against observed events
4. Report whether CropCast provides earlier/more specific warnings

---

## 6. Contributions Summary

### 6.1 Methodological Contributions

| Contribution | Strength |
|--------------|----------|
| Blocked CV with buffer for NWP verification | Standard, correctly implemented |
| Multiple truth sources (ERA5, IMD, NASA) | Good robustness check |
| Direct event models for rare hazards | Addresses known limitation |
| MOS+QRNN combination analysis | Incremental improvement |

### 6.2 Application Contributions

| Contribution | Strength |
|--------------|----------|
| First (?) multi-model post-processing for Kerala | Geographic novelty |
| Stage-specific hazard probabilities | Practical application |
| Live deployment with caching | Engineering contribution |
| Malayalam language support | Accessibility |

### 6.3 What's Missing

| Gap | Impact |
|-----|--------|
| Station-level verification | Limits accuracy claims |
| Farmer decision value experiment | Limits utility claims |
| Comparison with existing services | Limits novelty claims |
| Field validation | Limits usability claims |

---

## 7. Related Work Comparison

### 7.1 International Comparison

| System | Location | Crop | Method | CropCast Difference |
|--------|----------|------|--------|---------------------|
| AgEagle | USA | Various | Satellite + NWP | No post-processing |
| Agrimetrics | UK | Various | Data platform | Not crop-stage specific |
| aWhere | Global | Various | ML weather | Commercial, not open |
| CHIRPS | Africa | Various | Satellite rainfall | Not NWP-based |

### 7.2 Indian Comparison

| System | Region | Method | CropCast Difference |
|--------|--------|--------|---------------------|
| AIDA | Andhra Pradesh | ML + satellite | Different data sources |
| Sowing App (ICRISAT) | Semi-arid India | Rainfall analysis | Not NWP post-processing |
| CropIn | Pan-India | Farm management | Not weather-focused |

---

## 8. Recommendations for Strengthening Novelty

### 8.1 Essential Before Publication

1. **Compare with Meghdoot:** Show CropCast provides value beyond existing services
2. **IMD station verification:** At least for 1-2 stations if data available
3. **Literature review:** Explicitly cite and compare to related Indian systems

### 8.2 Would Strengthen Paper

1. Farmer pilot study (even small N)
2. Cost-loss decision analysis
3. Seasonal forecast extension (beyond 6 days)

### 8.3 Future Work (Not Required Now)

1. Crop model coupling
2. Satellite data integration
3. Multi-district extension

---

## 9. Honest Self-Assessment

### 9.1 What We Can Claim

- "ML post-processing improves CRPS by X% over raw NWP for Palakkad"
- "Stage-specific hazard probabilities can be derived from calibrated quantiles"
- "Direct event models address the quantile floor limitation"
- "A live system is feasible and deployable"

### 9.2 What We Cannot Claim (Yet)

- "Farmers benefit from this system" (no farmer testing)
- "This is better than existing services" (no comparison)
- "Improvements transfer to station observations" (limited verification)
- "Agricultural thresholds are validated" (literature-based)

---

## 10. Conclusion

The project makes a **moderate contribution** to agricultural informatics:

1. **Genuine:** Multi-model NWP post-processing for Kerala rice
2. **Incremental:** Direct event models, stage-specific warnings
3. **Practical:** Live deployment with caching and multi-language

**Novelty is geographic and application-oriented, not methodological.**

This is appropriate for journals that value application papers (Computers and Electronics in Agriculture, Smart Agricultural Technology) rather than methods journals (Monthly Weather Review, J. Applied Meteorology).
