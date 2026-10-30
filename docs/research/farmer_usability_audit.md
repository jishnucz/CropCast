# Farmer Usability Audit

**Date:** 2026-10-30  
**Auditor role:** Human-centered design researcher, farmer usability specialist  
**Method:** Heuristic evaluation of existing screens  
**Status:** No actual farmer testing conducted

---

## 1. Executive Summary

The CropCast application has been evaluated against usability heuristics for farmers with:
- Limited technical literacy
- Potential smartphone unfamiliarity
- Malayalam preference
- Intermittent connectivity
- Low-cost Android devices

**Overall assessment:** The application is **research-grade**, not farmer-ready. Significant usability improvements are needed before field deployment.

| Criterion | Score | Notes |
|-----------|-------|-------|
| Immediate comprehension | 4/10 | Too much information on first view |
| Action clarity | 5/10 | Advice exists but not prominently displayed |
| Probability understanding | 3/10 | Percentages may confuse farmers |
| Malayalam quality | 6/10 | Translation exists, naturalness uncertain |
| Offline capability | 7/10 | Last forecast saved, fallback works |
| Low-bandwidth | 6/10 | API caching reduces requests |
| Touch accessibility | 5/10 | Some targets may be small |

---

## 2. Screen-by-Screen Evaluation

### 2.1 Home Screen ("This Week")

**Current content:**
- Current weather conditions (temperature, humidity, rainfall, wind)
- Six-day forecast strip (rain bars, temperatures, stage risk)
- Hazard probabilities
- Advice text
- CSV download and WhatsApp share buttons

**Heuristic evaluation:**

| Question | Assessment |
|----------|------------|
| Can farmer understand in 5 seconds? | **No.** Too many numbers, graphs, and options |
| Is most important warning visible? | **Partially.** Stage-specific advice exists but competes with other elements |
| Are probabilities understandable? | **Unlikely.** "23% chance of heavy rain" requires probability literacy |
| Does farmer know what action to take? | **Partially.** Advice text exists but buried among data |

**Recommendations:**
1. Lead with the single most important warning
2. Use simple language: "Rain likely tomorrow. Check your drainage."
3. Move detailed forecast below the fold
4. Use icons + color instead of percentages for risk levels

### 2.2 District Map

**Current content:**
- Map showing all 12 locations
- Color-coded by selected hazard probability
- Segmented control to switch hazards

**Assessment:**
- **Good:** Visual overview of regional conditions
- **Problem:** Requires understanding of hazard categories
- **Question:** Do farmers think in terms of "district" or just their own field?

**Recommendations:**
1. Add "Your location" marker if location is set
2. Simplify legend: "Low / Moderate / High risk" instead of percentages

### 2.3 Smart Advisor (Chat)

**Current content:**
- Text input
- Voice input
- Photo upload for leaf check
- Conversation history
- Suggested questions

**Assessment:**

| Strength | Weakness |
|----------|----------|
| Natural language interaction | Requires typing skill |
| Voice input available | Requires quiet environment, clear speech |
| Photo analysis integrated | May not understand image quality needs |
| Malayalam support | Quality of ML responses untested |

**Critical question:** Do farmers prefer typing questions or would they prefer preset questions/buttons?

**Recommendations:**
1. Offer large preset question buttons prominently
2. Reduce reliance on free-text input
3. Test voice recognition with actual Malayalam accents

### 2.4 Leaf Check (Disease Detector)

**Current content:**
- Camera/upload/video options
- Rice/Other crop segmented control
- Top-3 disease classifications with probabilities
- Confidence warnings

**Assessment:**
- **Good:** Direct utility (identify leaf problem)
- **Problem:** Probabilities (98.4% confidence) may mislead
- **Problem:** Class labels are English (Leaf Blast, Brown Spot)

**Recommendations:**
1. Translate disease names to Malayalam
2. Show "Likely: [disease name]" instead of percentages
3. Add action: "What to do about [disease]" button
4. Warn about image quality requirements

### 2.5 Farm Planner

**Current content:**
- Calendar (stage timeline)
- Water balance (6-day ETc vs rainfall)
- Pests (scouting guide)
- Inputs (fertilizer calculator)
- Schemes (government programs)

**Assessment:**
- **Calendar:** Good visual, but no interaction
- **Water balance:** Useful but technical (ETc, deficit in mm)
- **Pests:** Good reference information
- **Inputs:** Calculator is practical but assumes standard rates
- **Schemes:** Useful but needs updating

**Recommendations:**
1. Simplify water balance: "This week: 15 mm rain expected, crop needs 25 mm. Plan to irrigate."
2. Add local language pest names
3. Test fertilizer calculator against local recommendations

### 2.6 Analysis & Research

**Current content:**
- CRPS scores, skill percentages, reliability charts
- Comparison tables
- Technical methodology

**Assessment:** This is a **research dashboard**, not a farmer feature. It serves journal reviewers and researchers, not farmers.

**Recommendation:** 
- Keep but mark clearly as "For researchers"
- Consider hiding from farmer view or moving to separate "Research" mode

### 2.7 Help & Offline

**Current content:**
- Saved forecast display
- How to read forecasts
- Kisan Call Centre helpline

**Assessment:**
- **Good:** Helpline is practical
- **Good:** Offline fallback works
- **Problem:** Help text may be too detailed

---

## 3. Language Evaluation

### 3.1 Malayalam Translation

The app uses `frontend/src/i18n.js` for translations.

**Sample translations (from i18n.js):**
```
"useMyLocation": "എന്റെ സ്ഥാനം"
"noStage": "ഘട്ടമില്ല"
"Germination": "മുളപൊട്ടൽ"
```

**Assessment:**
- Translations exist for core terms
- Naturalness of full sentences is uncertain
- Agricultural terminology (stage names, pest names) needs validation

**Recommendation:** Have a native Malayalam-speaking agricultural officer review all messages.

### 3.2 Advice Text Quality

From `rice_practices.csv`, advice is in English:
> "Heavy rain likely at germination: keep drainage channels open to avoid seed rot."

This needs natural Malayalam translation, not literal translation:
> ✓ "മഴയ്ക്ക് സാധ്യതയുണ്ട്. ഓടകൾ വൃത്തിയാക്കുക."
> ✗ "കനത്ത മഴ സാധ്യത: ഡ്രെയിനേജ് ചാനലുകൾ തുറന്ന് സൂക്ഷിക്കുക."

---

## 4. Probability Communication

### 4.1 Current Approach

The app shows probabilities as percentages:
- "23% chance of heavy rain"
- "Rain 35 mm+ 15%"

### 4.2 Research on Probability Literacy

General population struggles with probability interpretation. Farmers may:
- Treat 30% as "will happen"
- Ignore probabilities below 50%
- Not understand confidence intervals

### 4.3 Recommendations

Use verbal descriptors instead of numbers:

| Probability | Current | Recommended |
|-------------|---------|-------------|
| <10% | "8%" | "Unlikely" |
| 10-30% | "23%" | "Possible" |
| 30-60% | "45%" | "Likely" |
| >60% | "72%" | "Very likely" |

The app already has `pct()` function with `<5%`, `>95%` labels. Extend this approach.

---

## 5. Accessibility Evaluation

### 5.1 Touch Targets

**Standard:** Touch targets should be ≥44×44 pixels (Apple HIG) or 48×48 dp (Android).

**Assessment:** Not measured precisely, but some buttons appear small.

### 5.2 Color Contrast

The design system (`app.css`) uses:
- Ink: `#15212c`
- Canvas: `#eef1f4`
- Rain: `#1f5fa8`
- Heat: `#b8461b`

**Assessment:** Likely adequate but needs WCAG AA verification.

### 5.3 Font Size

**Recommendation:** Base font size should be ≥16px for body text. Verify on low-end Android devices.

---

## 6. Connectivity Handling

### 6.1 Current Implementation

- `localStorage` caches last forecast (`cc_last_forecast`)
- Service worker (`sw.js`) caches static assets
- Offline page shows cached data with timestamp
- API requests use TTL cache (`getJSON` with 10-min TTL)

### 6.2 Assessment

**Good:**
- Offline fallback exists
- Last forecast is shown when offline
- Clear "Last updated" timestamp

**Improvement needed:**
- What happens if app hasn't been used for days?
- Does farmer understand cached data is old?

---

## 7. Device Compatibility

### 7.1 Target Devices

Assume:
- Low-cost Android (₹5,000-10,000)
- Android 8+ (Go edition possible)
- 2-3 GB RAM
- 720p screen
- Slow network (2G/3G in rural areas)

### 7.2 Performance Concerns

- Image model (ViT) may be slow on low-end devices
- Video analysis extracts frames (memory intensive)
- First load may be slow (model download)

**Recommendation:** Test on actual low-end devices (e.g., Redmi 9A, Realme C-series).

---

## 8. Feature Prioritization for Farmers

### 8.1 Essential (Keep and Improve)

| Feature | Why Essential |
|---------|---------------|
| Today's weather | Immediate utility |
| Tomorrow's forecast | Most actionable |
| Stage-specific advice | Core value proposition |
| Offline mode | Rural connectivity |

### 8.2 Simplify

| Feature | Current Issue |
|---------|---------------|
| Probability displays | Use verbal labels |
| Water balance | Translate to "irrigate or not" |
| Hazard charts | Reduce to simple risk levels |

### 8.3 Consider Removing/Hiding

| Feature | Reason |
|---------|--------|
| Research dashboard | Not for farmers |
| Detailed metrics | Technical |
| Fan charts | Research visualization |

### 8.4 Add

| Feature | Farmer Need |
|---------|-------------|
| Simple "What to do today" | Primary interface |
| Large preset question buttons | Reduce typing |
| Voice playback of advice | Accessibility |

---

## 9. Usability Testing Protocol

### 9.1 Test Participants

- 5-10 farmers per round
- Mix of smartphone experience levels
- Different taluks (highland/lowland)
- Include 2-3 Agricultural Officers

### 9.2 Test Tasks

1. "What is the weather tomorrow?"
2. "Is it going to rain heavily this week?"
3. "Should I fertilize today?"
4. "What is wrong with this leaf?" (show photo)
5. "When should I harvest?"

### 9.3 Metrics

- Task completion rate
- Time to find information
- Comprehension accuracy (what did they understand?)
- Errors made
- Subjective satisfaction

### 9.4 Output

- Ranked list of usability issues
- Severity ratings
- Design recommendations

---

## 10. Conclusions

### 10.1 Current State

The application is a **research prototype** with:
- ✓ Complete functionality
- ✓ Multi-language support
- ✓ Offline capability
- ✗ Farmer-optimized interface
- ✗ Probability communication
- ✗ Validated translations

### 10.2 Before Field Deployment

1. Simplify main screen to "what to do today"
2. Replace percentage probabilities with verbal labels
3. Validate Malayalam translations with agricultural officers
4. Test on low-end devices
5. Conduct usability testing with 10+ farmers

### 10.3 Honest Statement

If this app were given to a Palakkad farmer today:
- They could probably navigate to weather information
- They might not understand probability statements
- They might find the advisor useful for pest/disease queries
- They would likely prefer simpler, more direct advice

**Field testing is required before claiming usability.**
