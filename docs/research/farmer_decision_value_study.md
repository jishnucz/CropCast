# Farmer Decision-Value Study Design

**Date:** 2026-10-30  
**Purpose:** Design an experiment to measure whether CropCast improves farmer decisions

---

## 1. Motivation

Forecast accuracy does not equal agricultural value.

A system can have high CRPS skill but:
- Issue warnings farmers cannot act on
- Provide timing farmers don't need
- Use language farmers don't understand
- Create false alarms that erode trust

**This study measures decision value, not just forecast skill.**

---

## 2. Research Questions

1. Do CropCast warnings lead to different farmer decisions compared to existing information sources?

2. Are CropCast recommendations associated with better outcomes (or at least avoided losses)?

3. Do farmers understand and trust CropCast warnings?

4. What is the economic value of CropCast information (if any)?

---

## 3. Study Design Options

### 3.1 Option A: Retrospective Simulation (Feasible Now)

**Method:**
- Use historical weather events (from ERA5/IMD)
- Simulate what CropCast would have warned
- Compare with what Meghdoot/IMD warned
- Evaluate hit rates, false alarm rates, lead times

**Pros:** Can be done with existing data  
**Cons:** Does not measure farmer behavior

### 3.2 Option B: Prospective Pilot (Requires Field Work)

**Method:**
- Recruit 20-40 farmers across taluks
- Provide CropCast access for one season
- Compare decisions with control group (Meghdoot only)
- Survey farmer experiences

**Pros:** Measures actual behavior  
**Cons:** Requires field infrastructure, ethics approval

### 3.3 Option C: Decision-Theoretic Analysis (Analytical)

**Method:**
- Define decision thresholds for each action
- Calculate expected loss under CropCast vs alternatives
- Use cost-loss framework

**Pros:** Quantitative economic value  
**Cons:** Requires cost/loss estimates

---

## 4. Recommended Design: Hybrid Approach

Combine A and C now; plan B for future.

### Phase 1: Retrospective Comparison (4-6 weeks)

Compare CropCast warnings with:
1. IMD district forecasts (5-day)
2. Meghdoot agromet advisories
3. Raw NWP ensemble

For historical events:
- Heavy rain episodes (>35 mm)
- Heat events (>35°C)
- Extended dry spells (>5 days)

Metrics:
- Warning lead time
- Hit rate
- False alarm rate
- Specificity (stage-appropriate?)

### Phase 2: Cost-Loss Analysis (2-4 weeks)

For each hazard-stage combination:

| Scenario | Cost/Loss |
|----------|-----------|
| Take action, event occurs | C (action cost, no loss) |
| Take action, no event | C (action cost, wasted) |
| No action, event occurs | L (crop loss) |
| No action, no event | 0 (ideal) |

Value of perfect forecast:
V = min(C, αL) where α = event base rate

Value of CropCast:
V_crop = max(0, L × (H × α - F × (1-α)) - C × (H × α + F × (1-α)))

Where H = hit rate, F = false alarm rate

### Phase 3: Farmer Pilot (Future, 1 season)

Protocol:
1. Recruit 40 farmers (20 CropCast, 20 control)
2. Both groups receive Meghdoot; treatment group gets CropCast
3. Track decisions and outcomes for one season
4. Survey at end of season

---

## 5. Cost-Loss Estimates (Preliminary)

### 5.1 Action Costs

| Action | Estimated Cost | Notes |
|--------|----------------|-------|
| Drain field | ₹500-1000 | Labor, fuel for pump |
| Irrigate (supplementary) | ₹2000-5000 | Depends on source |
| Early harvest | ₹3000-5000 | Combine/labor |
| Fertilizer delay | ₹0-500 | Opportunity cost |

### 5.2 Loss Estimates (if no action and event occurs)

| Event | Stage | Loss Estimate | Notes |
|-------|-------|---------------|-------|
| Heavy rain | Germination | ₹10,000-20,000/ha | Seed rot, resowing |
| Heavy rain | Maturity | ₹20,000-40,000/ha | Lodging, grain loss |
| Heat >35°C | Flowering | ₹15,000-30,000/ha | Spikelet sterility |
| Dry spell | Grain filling | ₹10,000-25,000/ha | Reduced grain weight |

**Note:** These are rough estimates. Local validation needed.

### 5.3 Break-Even Analysis

For an action to be worth taking:
P(event) × L > C

Example: Draining field (C = ₹500) to prevent germination seed rot (L = ₹15,000)
Break-even probability: 500/15000 = 3.3%

If CropCast says P(rain>35mm) = 30%, action is worth taking.

---

## 6. Metrics for Decision Value

### 6.1 Forecast-Based Metrics

| Metric | Formula | Interpretation |
|--------|---------|----------------|
| Hit rate (H) | Hits / (Hits + Misses) | Proportion of events warned |
| False alarm rate (F) | FA / (FA + Correct negatives) | Proportion of non-events warned |
| False alarm ratio (FAR) | FA / (Hits + FA) | Proportion of warnings that were wrong |
| Critical success index | Hits / (Hits + Misses + FA) | Overall warning quality |

### 6.2 Decision-Based Metrics

| Metric | What It Measures |
|--------|------------------|
| Action rate | Proportion of farmers who took action given warning |
| Compliance | Did farmer follow recommendation? |
| Outcome | Did action prevent loss? (hard to measure) |
| Satisfaction | Self-reported usefulness |

### 6.3 Economic Metrics

| Metric | Interpretation |
|--------|----------------|
| Relative economic value (REV) | Value relative to perfect forecast |
| Cost-loss optimal threshold | Probability at which action is optimal |
| Expected value of information | Benefit of CropCast over baseline |

---

## 7. Data Collection for Pilot

### 7.1 Baseline Survey (Before Season)

- Farm characteristics (size, irrigation, variety)
- Current information sources
- Decision-making habits
- Smartphone usage

### 7.2 Event Logging (During Season)

For each warning issued:
- Date, hazard, probability, recommendation
- Did farmer receive? (app log)
- Did farmer act? (survey/interview)
- What action taken?
- What actually happened (weather)?

### 7.3 End-of-Season Survey

- Overall yield estimate
- Major losses experienced
- Which warnings were useful?
- Trust in system (Likert scale)
- Willingness to continue using

---

## 8. Sample Size Considerations

### 8.1 For Retrospective Analysis

- Use full 22-month record
- All 12 locations
- ~100 heavy rain events, ~50 heat events, ~200 dry spells
- Adequate for comparison statistics

### 8.2 For Farmer Pilot

Minimum sample:
- 20 treatment (CropCast + Meghdoot)
- 20 control (Meghdoot only)
- Across multiple taluks
- One full season

Power analysis:
- To detect 20% difference in action rate with 80% power, need ~50 farmers per group
- Smaller study is exploratory only

---

## 9. Ethical Considerations

### 9.1 For Retrospective Study

- Uses historical data only
- No direct farmer involvement
- No ethics approval needed

### 9.2 For Farmer Pilot

- Informed consent required
- No coercion (participation voluntary)
- Control group not disadvantaged (they still get Meghdoot)
- Data anonymization
- Results sharing with participants

---

## 10. Limitations to Acknowledge

1. **Confounding:** Farmers receive multiple information sources
2. **Outcome measurement:** Hard to attribute yield to specific decisions
3. **Hawthorne effect:** Farmers may behave differently when observed
4. **Single season:** Weather conditions may not be representative
5. **Selection bias:** Volunteer farmers may be more tech-savvy

---

## 11. Timeline and Resources

### Phase 1: Retrospective (Can Start Now)

| Task | Time | Resources |
|------|------|-----------|
| Collect Meghdoot advisories | 1 week | Online archives |
| Simulate CropCast warnings | 1 week | Existing code |
| Compare hit/false alarm rates | 1 week | Analysis code |
| Write comparison report | 1 week | - |

### Phase 2: Cost-Loss Analysis

| Task | Time | Resources |
|------|------|-----------|
| Estimate costs (literature) | 1 week | Literature review |
| Calculate economic value | 1 week | Analysis code |
| Sensitivity analysis | 1 week | - |

### Phase 3: Farmer Pilot (Future)

| Task | Time | Resources |
|------|------|-----------|
| Ethics approval | 2-4 weeks | Institution |
| Farmer recruitment | 2 weeks | Local contacts |
| Season monitoring | 4 months | Field support |
| Analysis and reporting | 2-4 weeks | - |

---

## 12. Conclusion

The decision-value study is essential for claiming CropCast is useful to farmers.

**Minimum requirement before publication:**
- Retrospective comparison with Meghdoot (Phase 1)
- Basic cost-loss analysis (Phase 2)

**Ideal (but not required for initial publication):**
- Farmer pilot study (Phase 3)
- Actual outcome tracking

Without decision-value evidence, claims must be limited to "forecast skill" not "farmer benefit."
