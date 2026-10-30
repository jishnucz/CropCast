# Decision Support Design

**Date:** 2026-10-30  
**Purpose:** Evaluate whether CropCast provides genuine decision support, not just information display

---

## 1. Current Architecture

```
Weather API (Open-Meteo)
    ↓
Raw NWP forecasts (GFS, ECMWF, ICON)
    ↓
ML Post-processing (QRNN)
    ↓
Calibrated quantiles (5-95%)
    ↓
Hazard probabilities (from quantiles or direct models)
    ↓
Rice stage determination (from calendar + sowing date)
    ↓
Stage-specific advice selection (from STAGE_ADVICE dict)
    ↓
Display in frontend
```

### 1.1 What the System Does Well

1. **Combines multiple NWP sources:** GFS, ECMWF, ICON → reduces individual model bias
2. **Produces probabilistic forecasts:** Not just point forecasts, but uncertainty ranges
3. **Links to crop stages:** Advice changes based on growth stage
4. **Cites sources:** Knowledge base includes KAU Package of Practices references

### 1.2 What the System Lacks

1. **Field-specific context:** Same advice for all farmers at a location
2. **Decision optimization:** No cost-loss framework
3. **Action feasibility:** Assumes farmer can always act
4. **Feedback loop:** No learning from farmer actions/outcomes

---

## 2. A Better Decision Support Framework

### 2.1 Decision-Theoretic Approach

True decision support should answer:

| Question | Current Implementation | Ideal Implementation |
|----------|------------------------|----------------------|
| What is likely? | ✓ Hazard probabilities | ✓ Same |
| How confident? | ✓ Quantile ranges | ✓ Same, simplified |
| What should I do? | Partial (stage advice) | Cost-loss optimal action |
| Why this action? | Weak | Explicit reasoning |
| What if I'm wrong? | Not addressed | Show miss/false alarm costs |
| What if I can't act? | Not addressed | Alternative actions |

### 2.2 Recommended Architecture

```
Farmer inputs (optional):
  - Location (required)
  - Crop variety (optional, affects stage duration)
  - Sowing date (required for stage)
  - Current field conditions (optional)
  - Irrigation availability (optional)
        ↓
Weather prediction layer:
  - Calibrated probabilistic forecasts
  - Hazard probabilities (rain, heat, dry)
        ↓
Crop context layer:
  - Current growth stage
  - Stage-specific vulnerabilities
  - Critical weather thresholds
        ↓
Decision analysis layer:
  - What is at risk? (stage × hazard × field condition)
  - What actions are possible?
  - Cost of action vs cost of inaction
        ↓
Recommendation layer:
  - Primary action
  - Confidence level
  - Reason
  - Alternative if primary not feasible
        ↓
Farmer interface:
  - Simple, stage-appropriate message
  - Action button (learn more, dismiss, done)
```

---

## 3. Recommendation Quality Audit

### 3.1 Current Advice Examples

From `nwp_advisory.py` STAGE_ADVICE:

| Stage | Hazard | Current Advice |
|-------|--------|----------------|
| Germination | rain_35 | "Heavy rain likely at germination: keep drainage channels open to avoid seed rot." |
| Vegetative | heat_36 | "Heat above 36 C likely: maintain 2-3 cm standing water." |
| Flowering | heat_35 | "Heat above 35 C likely at flowering: keep 5-7 cm standing water; avoid N top-dressing." |
| GrainFilling | dry_day | "Dry weather likely at grain filling: plan supplementary irrigation." |
| Maturity | rain_35 | "Heavy rain likely near maturity: harvest early if grain is mature." |

### 3.2 Assessment

**Strengths:**
- Stage-specific
- Actionable (drain, maintain water, harvest)
- Based on agronomic principles

**Weaknesses:**
- Binary (advice appears at probability threshold, not graduated)
- No urgency indicator
- No feasibility check (can farmer actually irrigate?)
- Same advice regardless of probability (30% vs 80%)

### 3.3 Improved Advice Format

**Current:**
> "Heavy rain likely at germination: keep drainage channels open to avoid seed rot."

**Better:**
> **Tomorrow: Heavy rain likely (70%)**
> 
> Your rice is at germination. Heavy rain can cause seed rot.
> 
> **What to do:** Check drainage channels today. Clear any blockages so water can escape.
> 
> **If you can't do this:** Seedlings may survive brief flooding; monitor after rain stops.

---

## 4. Graduated Response System

### 4.1 Risk Level Framework

| Probability | Risk Level | Visual | Urgency |
|-------------|------------|--------|---------|
| <15% | Low | Green | No action needed |
| 15-40% | Moderate | Yellow | Be prepared |
| 40-70% | High | Orange | Take action today |
| >70% | Very High | Red | Act immediately |

### 4.2 Implementation

The current `riskClass()` function in `WeekStrip.jsx`:
```javascript
export const riskClass = (p) => 
  (p == null ? "risk-none" : p >= 0.6 ? "risk-high" : p >= 0.3 ? "risk-mod" : "risk-low");
```

This is reasonable but could be extended to four levels and drive advice intensity.

---

## 5. Field Context Integration

### 5.1 What Additional Inputs Would Help?

| Input | How It Helps | Priority |
|-------|--------------|----------|
| Sowing date | Stage calculation (already used) | Essential |
| Variety duration | Adjust stage calendar | Nice to have |
| Irrigation availability | Filter irrigation advice | High |
| Current water level | Tailor water advice | Medium |
| Soil type | Adjust drainage advice | Medium |
| Field elevation | Flood risk assessment | Low |

### 5.2 Minimal Viable Input

Required: **Location + Sowing date**

This is already implemented. Additional inputs should be optional enhancements.

---

## 6. Honest Limitation Statements

Every recommendation should acknowledge uncertainty:

| Limitation | How to Communicate |
|------------|-------------------|
| Forecast uncertainty | "There is a 70% chance of rain; this means rain is likely but not certain." |
| Spatial variability | "This forecast is for [location]. Your field may differ." |
| Stage estimation | "Based on your sowing date. Actual stage may vary by a few days." |
| Generic thresholds | "These thresholds are general guidelines. Your field may need different treatment." |

---

## 7. Feedback and Learning

### 7.1 Current State

No feedback mechanism exists. The app does not learn from:
- Farmer actions
- Actual outcomes
- Forecast verification at farmer level

### 7.2 Future Enhancement

Consider adding:
1. "Was this advice helpful?" (thumbs up/down)
2. "Did the forecast come true?" (optional verification)
3. "What did you do?" (action tracking)

This data could:
- Improve recommendations over time
- Validate forecast value
- Build trust through transparency

---

## 8. Comparison with Ideal Decision Support

### 8.1 Clinical Decision Support Analogy

Medical decision support systems (well-studied field) use:
1. **Patient data + symptoms**
2. **Evidence-based rules**
3. **Risk-benefit analysis**
4. **Alternative options**
5. **Uncertainty acknowledgment**

### 8.2 Agricultural Translation

| Medical DSS | Agricultural DSS (CropCast) |
|-------------|---------------------------|
| Patient data | Field data (location, variety, stage) |
| Symptoms | Current conditions (weather, pests) |
| Diagnosis | Hazard identification |
| Treatment options | Possible actions |
| Risk-benefit | Cost-loss analysis |
| Prognosis | Forecast uncertainty |

### 8.3 Gap Analysis

CropCast has:
- ✓ Location data
- ✓ Stage calculation
- ✓ Hazard identification
- Partial: Possible actions (advice exists)
- ✗ Cost-loss analysis
- Partial: Forecast uncertainty (quantiles exist, not well communicated)

---

## 9. Recommendations for Improvement

### 9.1 Short-Term (Can Implement Now)

1. **Graduate advice intensity by probability:**
   - <30%: "Monitor conditions"
   - 30-60%: "Prepare to act"
   - >60%: "Take action now"

2. **Add "What to do" button after each advice:**
   - Links to detailed practice from `rice_practices.csv`

3. **Show alternative actions:**
   - "If you cannot irrigate, consider..."

### 9.2 Medium-Term (Requires Design)

1. **Collect minimal field context:**
   - One-time: Irrigation availability, soil type
   - Update as needed

2. **Add feedback mechanism:**
   - Simple "Was this helpful?" after each warning

3. **Simplify probability communication:**
   - Use verbal labels, icons, colors

### 9.3 Long-Term (Research)

1. **Cost-loss optimization:**
   - Estimate action costs
   - Estimate potential losses
   - Recommend action when E[benefit] > E[cost]

2. **Personalization:**
   - Learn from farmer feedback
   - Adjust thresholds based on field outcomes

---

## 10. Conclusion

CropCast is a **weather information system with stage-aware advice**, not a full decision support system.

To become genuine decision support, it needs:
1. Graduated recommendations based on probability (not just threshold triggers)
2. Acknowledgment of uncertainty in farmer-facing messages
3. Alternative actions when primary action is infeasible
4. Feedback mechanism for continuous improvement

These improvements are achievable without major architectural changes.
