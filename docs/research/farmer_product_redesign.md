# Farmer Product Redesign

**Date:** 2026-10-30  
**Purpose:** Redesign recommendations for farmer-facing interface  
**Status:** Design recommendations (not implemented)

---

## 1. Design Philosophy

### 1.1 Current State: Research Tool

The current interface serves researchers:
- Multiple data visualizations
- Probability percentages
- Technical terminology
- Comprehensive but overwhelming

### 1.2 Target State: Farmer Tool

The redesigned interface should:
- Answer "What should I do today?" in 5 seconds
- Use natural Malayalam
- Work on low-end phones
- Build trust through simplicity

---

## 2. Proposed Information Architecture

### 2.1 Farmer Mode (Default)

```
Home
├── Today's Situation (hero)
│   ├── Current weather
│   ├── Today's advice (if any)
│   └── Risk level indicator
├── This Week (collapsed)
│   ├── Daily forecast cards
│   └── Stage-based warnings
├── Ask (bottom nav)
│   ├── Preset questions
│   └── Voice/text input
├── My Field (bottom nav)
│   ├── Location
│   ├── Sowing date
│   └── Current stage
└── Help
```

### 2.2 Research Mode (Hidden)

```
Research (accessible via settings)
├── Accuracy Dashboard
├── Metrics Tables
├── Comparison Charts
└── API Documentation
```

---

## 3. Screen Redesigns

### 3.1 Home Screen: "Today's Situation"

**Current:** Weather dashboard with multiple metrics, charts, tables

**Proposed:**

```
┌─────────────────────────────────────┐
│  📍 Pattambi                        │
│  Grain Filling (Day 82)             │
├─────────────────────────────────────┤
│                                     │
│  ⚠️ ALERT: Dry weather ahead        │
│  Plan irrigation by Wednesday       │
│                                     │
│  [What should I do?]                │
│                                     │
├─────────────────────────────────────┤
│  Now: 32°C ☀️ | Tomorrow: 34°C      │
│  Rain unlikely next 3 days          │
├─────────────────────────────────────┤
│  [Home] [Ask] [My Field] [Help]     │
└─────────────────────────────────────┘
```

**Key changes:**
1. Lead with the most important alert
2. Single action button
3. Minimize weather details
4. Large text and touch targets

### 3.2 Risk Communication

**Current:** "30% chance of heavy rain"

**Proposed verbal scale:**

| Probability | Display | Color | Icon |
|-------------|---------|-------|------|
| <15% | "Unlikely" | Green | ✓ |
| 15-40% | "Possible" | Yellow | ! |
| 40-70% | "Likely" | Orange | ⚠️ |
| >70% | "Very likely" | Red | 🚨 |

### 3.3 Advice Format

**Current:**
> "Heavy rain likely at germination: keep drainage channels open to avoid seed rot."

**Proposed:**

```
┌─────────────────────────────────────┐
│  ⚠️ Heavy Rain Likely Tomorrow      │
│                                     │
│  Your crop: Germination stage       │
│  Risk: Seed rot if waterlogged      │
│                                     │
│  What to do:                        │
│  → Check drainage channels today    │
│  → Clear any blockages              │
│                                     │
│  [I did this ✓] [Learn more]        │
└─────────────────────────────────────┘
```

### 3.4 Ask Screen

**Current:** Chat interface with text input

**Proposed:** Preset questions + optional text

```
┌─────────────────────────────────────┐
│  Ask a Question                     │
├─────────────────────────────────────┤
│                                     │
│  [Should I irrigate?]               │
│                                     │
│  [What should I watch for now?]     │
│                                     │
│  [How do I control stem borer?]     │
│                                     │
│  [What is this leaf problem? 📷]    │
│                                     │
│  ─────────────────────────          │
│  [🎤] Type your question...         │
│                                     │
└─────────────────────────────────────┘
```

---

## 4. Malayalam Integration

### 4.1 Primary Interface in Malayalam

All farmer-facing text should be Malayalam by default:

```
┌─────────────────────────────────────┐
│  📍 പട്ടാമ്പി                         │
│  ധാന്യം നിറയൽ (82 ദിവസം)            │
├─────────────────────────────────────┤
│                                     │
│  ⚠️ മുന്നറിയിപ്പ്: വരണ്ട കാലാവസ്ഥ    │
│  ബുധനാഴ്ച മുമ്പ് ജലസേചനം ആസൂത്രണം   │
│  ചെയ്യുക                             │
│                                     │
│  [എന്താണ് ചെയ്യേണ്ടത്?]               │
│                                     │
└─────────────────────────────────────┘
```

### 4.2 Translation Quality

Priority for professional translation:
1. Alert messages (high frequency, high importance)
2. Action recommendations
3. Stage names and descriptions
4. Error messages

---

## 5. Accessibility Requirements

### 5.1 Touch Targets

Minimum 48×48 dp (Android Material Design guideline)

### 5.2 Font Sizes

- Headings: 20-24 sp
- Body: 16-18 sp
- Captions: 14 sp

### 5.3 Color Contrast

- Minimum 4.5:1 for normal text
- Minimum 3:1 for large text
- Test with color blindness simulators

### 5.4 Voice Support

- Voice input: Already available via Web Speech API
- Voice output: Add text-to-speech for advice
- Malayalam voices: Check availability on Android

---

## 6. Offline Design

### 6.1 Current State

- Last forecast cached in localStorage
- Timestamp shown when offline
- Service worker caches static assets

### 6.2 Improvements Needed

1. **Clear offline indicator:** "Last updated: 2 hours ago"
2. **Reduced functionality notice:** "New forecasts unavailable"
3. **Essential features work offline:**
   - Last forecast display ✓
   - Crop calendar ✓
   - Pest/disease reference ✓
   - Disease detector ✗ (needs model)

---

## 7. Low-End Device Optimization

### 7.1 Target Devices

- Redmi 9A, Realme C-series
- 2-3 GB RAM
- Android 8-10
- 720p screen
- 2G/3G connectivity

### 7.2 Optimizations

1. **Reduce initial load:**
   - Lazy load research components
   - Defer image model loading
   - Minimize JavaScript bundle

2. **Reduce data usage:**
   - API caching (already implemented)
   - Compress responses
   - Avoid large images

3. **Test on real devices:**
   - Performance profiling
   - Memory usage monitoring
   - Battery consumption

---

## 8. Feature Removal Recommendations

### 8.1 Remove from Farmer View

| Feature | Reason | Alternative |
|---------|--------|-------------|
| CRPS charts | Technical | Research mode |
| Reliability diagrams | Technical | Research mode |
| Quantile fan charts | Technical | Simple bars |
| Significance tables | Technical | Research mode |
| Experiments section | Technical | Research mode |

### 8.2 Simplify

| Feature | Current | Proposed |
|---------|---------|----------|
| Water balance | ETc, Kc values | "Need 15mm irrigation" |
| Hazard probabilities | Percentages | Verbal labels |
| Forecast strip | 6 detailed days | 3 simple days + more |

### 8.3 Keep

| Feature | Reason |
|---------|--------|
| Today's weather | Essential context |
| Stage-specific advice | Core value |
| Disease detector | Practical utility |
| Offline mode | Connectivity reality |
| Voice input | Accessibility |

---

## 9. Trust-Building Features

### 9.1 Source Attribution

Every recommendation should cite source:
> Based on KAU Package of Practices

### 9.2 Accuracy Display

Simple statement:
> "Our forecasts have been [X]% accurate this season"

### 9.3 Government Association

If possible:
> "Developed with Kerala Agricultural University"
> "Data from India Meteorological Department"

### 9.4 Feedback Loop

> "Was this advice helpful? [Yes] [No]"

---

## 10. Implementation Priority

### 10.1 Phase 1: Essential (2 weeks)

- [ ] Simplified home screen with alert hero
- [ ] Verbal probability labels
- [ ] Preset question buttons
- [ ] Malayalam primary interface

### 10.2 Phase 2: Improvement (2 weeks)

- [ ] Voice output for advice
- [ ] Feedback mechanism
- [ ] Simplified water balance display
- [ ] Low-end device testing

### 10.3 Phase 3: Polish (2 weeks)

- [ ] Research mode separation
- [ ] Accessibility audit
- [ ] Performance optimization
- [ ] Field testing with farmers

---

## 11. Success Metrics

### 11.1 Usability Metrics

| Metric | Target |
|--------|--------|
| Time to find today's advice | <5 seconds |
| Comprehension accuracy | >80% |
| Task completion rate | >90% |
| Error rate | <5% |

### 11.2 Engagement Metrics

| Metric | Target |
|--------|--------|
| Daily active users | - |
| Session duration | 1-3 minutes |
| Return rate | >50% weekly |
| Feature adoption | - |

---

## 12. Conclusion

The current CropCast interface is functional but researcher-oriented. For farmer adoption:

1. **Simplify:** Lead with advice, not data
2. **Translate:** Malayalam-first design
3. **Clarify:** Verbal labels, not percentages
4. **Optimize:** Low-end device support

These changes do not require backend modifications—they are frontend redesigns that preserve all existing functionality while making it accessible to farmers.
