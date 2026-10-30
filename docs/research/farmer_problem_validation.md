# Farmer Problem Validation

**Date:** 2026-10-30  
**Auditor role:** Agricultural extension specialist, rice agronomist  
**Status:** Research hypotheses requiring field validation

---

## 1. Executive Summary

This document examines whether CropCast addresses genuine problems faced by paddy farmers in Palakkad district. The analysis is based on:

- Kerala Agricultural University (KAU) Package of Practices
- IRRI Rice Knowledge Bank recommendations
- Project data files (`rice_practices.csv`, `palakkad_crop_stress_thresholds.csv`)
- General agronomic literature

**Critical caveat:** No farmer interviews or field surveys have been conducted. These are research hypotheses, not validated farmer requirements.

---

## 2. Ranked Problem Matrix

| Rank | Problem | Farmer Decision | Advance Warning Needed | CropCast Addresses? | Confidence | Evidence |
|------|---------|-----------------|------------------------|---------------------|------------|----------|
| 1 | Heavy rain at flowering/maturity | Drain field, harvest early | 1-3 days | Yes (rain_35, heavy_rain_64) | Medium | KAU practices, lodging risk |
| 2 | Heat stress at flowering | Maintain water depth | 1-2 days | Yes (heat_35) | High | Jagadish et al. 2007 |
| 3 | Dry spell during grain filling | Plan irrigation | 2-5 days | Yes (dry_day) | High | KAU water management |
| 4 | Fertilizer application timing | Avoid rain before/after | 2-3 days | Partial (rain forecast) | Medium | Nutrient loss research |
| 5 | Pesticide spraying window | Avoid rain, wind | 1-2 days | Partial (weather only) | Low | General practice |
| 6 | Sowing/transplanting timing | Schedule planting | 3-7 days | Partial (calendar + weather) | Low | Seasonal decisions |
| 7 | Harvest timing | Avoid rain, assess ripeness | 2-5 days | Partial (rain at maturity) | Medium | KAU harvest guidance |

---

## 3. Detailed Problem Analysis

### 3.1 Problem 1: Heavy Rainfall and Waterlogging

**Does this occur in Palakkad?**  
Yes. Palakkad receives 1,200-3,500 mm rainfall (varies by taluk). The southwest monsoon (June-September) and northeast monsoon (October-November) bring heavy rain episodes.

**Which stage is affected?**  
- Germination: Seed rot, seedling mortality
- Flowering: Spikelet sterility from submergence
- Maturity: Lodging, grain sprouting, harvest loss

**What decision does the farmer make?**  
- Check/clear drainage channels
- Harvest early if grain is mature
- Avoid field operations during heavy rain

**How much advance warning is useful?**  
1-3 days. Drainage maintenance can be done in hours; harvest decisions need 1-2 days.

**Is 6-day forecast reliable enough?**  
Days 1-3: Useful. Days 4-6: Indicative only.

**What action can the farmer realistically take?**  
- Drainage: Feasible within hours
- Early harvest: Feasible if grain is mature (80%+ straw-colored)
- Avoid transplanting: Feasible

**What happens if the warning is wrong?**  
- False alarm: Unnecessary drainage work (low cost)
- Missed event: Potential crop loss (high cost)

**CropCast implementation:**  
`rain_35` (35.5 mm) and `heavy_rain_64` (64.5 mm) thresholds from IMD categories. Stage-specific advice in `rice_practices.csv`.

**Research gap:**  
The 35.5 mm threshold may not be the optimal agronomic threshold. Field drainage capacity varies by soil type and location.

---

### 3.2 Problem 2: Heat Stress at Flowering

**Does this occur in Palakkad?**  
Yes, but rare. March-May pre-monsoon can exceed 35°C. During monsoon seasons (Virippu, Mundakan), heat events are uncommon.

**Which stage is affected?**  
Flowering (anthesis). Rice is extremely sensitive to heat during the 2-3 hour morning flowering window.

**What decision does the farmer make?**  
- Maintain 5-7 cm standing water to cool canopy
- Avoid nitrogen top-dressing (increases heat sensitivity)
- In extreme cases, adjust planting dates (long-term)

**How much advance warning is useful?**  
1-2 days. Water depth can be adjusted within a day.

**Scientific basis:**  
Strong. Jagadish et al. 2007 (J. Exp. Bot.) established the 35°C threshold for spikelet sterility.

**CropCast implementation:**  
`heat_35` for flowering, `heat_36` for vegetative. Advice from `rice_practices.csv` row 13.

**Research gap:**  
The metrics show no heat events in the evaluation period during flowering windows. The warning has not been tested against actual events.

---

### 3.3 Problem 3: Dry Spell During Grain Filling

**Does this occur in Palakkad?**  
Yes, especially in:
- Attappadi (rain shadow, 1,200 mm annual)
- Late Mundakan season (November-December) when northeast monsoon weakens
- Puncha season (December-March) relies on irrigation

**Which stage is affected?**  
Grain filling. Water stress during this stage reduces grain weight and yield.

**What decision does the farmer make?**  
- Plan supplementary irrigation
- Coordinate with irrigation schedule (canals)
- Prioritize fields based on water availability

**How much advance warning is useful?**  
3-5 days. Irrigation scheduling requires planning.

**CropCast implementation:**  
`dry_day` (precip < 1 mm) hazard. Water balance endpoint `/api/water` computes ETc vs rainfall.

**Research gap:**  
The water balance uses FAO-56 Kc values for generic rice. Kerala-specific Kc calibration is not documented.

---

### 3.4 Problem 4: Fertilizer Application Timing

**Does this occur in Palakkad?**  
Yes. Kerala's high rainfall and acidic laterite soils make nutrient management critical.

**Farmer decision:**  
- Time nitrogen top-dressing to avoid heavy rain (runoff, leaching)
- Split applications: basal, tillering, panicle initiation

**What information is needed?**  
- 2-3 day rain forecast
- Current crop stage

**CropCast implementation:**  
Partial. The app shows rain forecasts but does not explicitly recommend fertilizer timing windows.

**Research gap:**  
No "safe to fertilize" indicator. The advisor (`rice_practices.csv` row 11) gives general guidance but not day-specific recommendations.

---

### 3.5 Problem 5: Pesticide/Fungicide Spraying

**Does this occur in Palakkad?**  
Yes. Pest and disease pressure varies by season and location.

**Farmer decision:**  
- Avoid spraying before rain (wash-off)
- Avoid spraying in wind (drift)
- Time sprays for morning or evening (efficacy)

**What information is needed?**  
- Rain probability for next 4-6 hours
- Wind speed

**CropCast implementation:**  
Weak. Current conditions show wind, but no explicit "spray window" recommendation.

**Research gap:**  
The app does not provide spray timing guidance. The AI advisor has pest control knowledge but does not integrate weather to recommend spray windows.

---

### 3.6 Problem 6: Sowing/Transplanting Timing

**Does this occur in Palakkad?**  
Yes. Timing varies by:
- Monsoon onset
- Water availability
- Labor availability

**Farmer decision:**  
- When to prepare nursery
- When to transplant

**CropCast implementation:**  
Partial. Calendar endpoint provides stage durations. No nursery preparation countdown.

**Research gap:**  
The app does not help with pre-season planning. It assumes a sowing date is already known.

---

### 3.7 Problem 7: Harvest Timing

**Does this occur in Palakkad?**  
Yes. Late Mundakan and Puncha harvests can coincide with unexpected rain.

**Farmer decision:**  
- Harvest early vs wait for full maturity
- Schedule threshing and drying

**CropCast implementation:**  
`rain_35` at maturity stage triggers advice. `rice_practices.csv` row 15 covers harvest timing.

**Research gap:**  
No decision model for "harvest now vs wait" that balances yield loss from early harvest against weather risk.

---

## 4. Problems NOT Currently Addressed

| Problem | Description | Why Not Addressed |
|---------|-------------|-------------------|
| Wind/lodging risk | Strong winds + rain cause lodging | Wind thresholds not defined |
| Waterlogging duration | Submergence tolerance varies by variety | Duration not forecast |
| Cold stress | Night temperatures < 15°C harm seedlings | Not in Palakkad context |
| Pest outbreak prediction | Weather conditions favor specific pests | No pest-weather model |
| Market/price timing | Sell early vs store | Outside scope |

---

## 5. Existing Government Services

Before claiming unique value, investigate overlap with:

| Service | What It Provides | Overlap with CropCast |
|---------|------------------|----------------------|
| IMD district forecast | 5-day weather | Weather forecast (no crop advice) |
| Meghdoot (ICAR-IMD) | Agromet advisories | Stage-specific advice (SMS) |
| mKisan | SMS advisories | Similar crop advice |
| KVK advisories | Local recommendations | Manual, not automated |

**Research gap:** We have not compared CropCast recommendations with Meghdoot advisories. This comparison is essential before claiming improvement.

---

## 6. Field Validation Requirements

Before publication, the following should be validated with farmers:

### 6.1 Priority Questions

1. Do you currently receive weather forecasts? How?
2. What weather information do you need but cannot get?
3. Have you experienced crop loss from:
   - Unexpected heavy rain?
   - Heat at flowering?
   - Dry spells?
4. What decisions would you change with better forecasts?
5. Would you use a smartphone app for this?
6. What language do you prefer?
7. How often would you check the app?

### 6.2 Sample Size and Locations

- Minimum 20-30 farmers across different taluks
- Include irrigation-dependent and rainfed areas
- Mix of small (<1 ha) and larger (>2 ha) holdings
- Include Agricultural Officers and KVK scientists

### 6.3 Validation Method

- Structured interviews (not surveys)
- Show app screens, record comprehension
- Ask about willingness to change decisions

---

## 7. Confidence Assessment

| Problem | Confidence Level | Justification |
|---------|------------------|---------------|
| Heavy rain impact | High | Documented in literature, observable |
| Heat at flowering | High | Strong scientific basis |
| Dry spell irrigation | High | Core water management |
| Fertilizer timing | Medium | Known but not quantified for Palakkad |
| Spray windows | Low | No threshold data |
| Sowing timing | Low | Pre-season decision, not 6-day |
| Harvest timing | Medium | Documented, risk-based |

---

## 8. Recommendations

### 8.1 For Immediate Implementation

1. **Add fertilizer timing indicator**: "Safe to fertilize" based on <5 mm rain for next 2 days
2. **Add spray window indicator**: Rain probability <20%, wind <10 km/h
3. **Improve harvest advice**: More specific "harvest now" recommendation

### 8.2 For Field Validation

1. Interview 30+ farmers across taluks before publication
2. Compare recommendations with Meghdoot/mKisan
3. Test comprehension of probability statements

### 8.3 For Honest Reporting

1. State that farmer validation is pending
2. Present problems as "addressed in principle" not "solved"
3. Acknowledge overlap with existing government services

---

## 9. Conclusion

CropCast addresses several genuine farmer problems, but:

1. **No field validation** has been conducted
2. **Overlap with existing services** is not analyzed
3. **Some problems** (spray timing, sowing planning) are weakly addressed
4. **Thresholds** are from literature, not local calibration

The system is a reasonable prototype for farmer decision support, but claims of farmer benefit require field evidence.
