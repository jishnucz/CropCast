# CropCast: likely questions from examiners and reviewers, with answers

Every number comes from the result files (`research/results/served.json`, `paper_tables.md`). If a number changes after a re-run, update it here.

---

### 1. "Point-scale forecast": how can a point determine the weather?

A point doesn't determine the weather; the weather models do.

**What the models give.** Their output is an average over a grid box of about 10–30 km (0.25° for ECMWF and GFS, and for IMD's rain grid).

**What the farmer experiences.** The weather at one spot: their field. A shower can drop 40 mm on one field and nothing on the next, inside the same grid box.

**What "point scale" means.** We forecast for the spot, not for the box average. The post-processor learns from past cases how the box values relate to what a rain gauge or thermometer measured at a station, including how much more variable a point is than a box. This is what model output statistics (MOS) was invented for (Glahn and Lowry, 1972); weather services have made station forecasts this way for 50 years.

**What it doesn't claim.** It doesn't claim to know exactly what will happen in a field. Its probabilities express the uncertainty that remains at small scale. That's why we give chances ("30% chance that rain spoils the spray") instead of a single number.

**Why it matters.** Before point calibration, the temperature "likely range" (80% interval) held the real station value only 51% of the time, because it was too narrow for a single spot. After calibration it held it 76% of the time; the aim is 80%.

### 2. You verified at only three stations. Does it work for every field?

**What is shown.** It works at three real IMD stations in three different climates:
- Thrissur, west of the Palakkad Gap;
- Palakkad, in the gap;
- Coimbatore, in the rain shadow.

**How transfer was tested.** Leave-one-station-out: the correction is learned at two stations and tested at the third. Transfer worked well for minimum temperature and partly for maximum temperature. Rain skill is positive at Palakkad and Thrissur and near zero at Coimbatore.

**What is assumed.** For the 11 block locations without a station, we assume they behave like the stations. That is an assumption, and the paper says so.

**What would strengthen it.** More gauges (KAU stations, KSDMA automatic weather stations) and the live log that started on 3 November 2026.

### 3. Why not deep learning? Isn't EMOS an old method?

We tested both on the same data:

| Method | Tmax CRPS (°C) | Rain CRPS (mm) |
|---|---|---|
| EMOS | 1.193 | 4.072 |
| QRNN | 1.197 | 4.118 |
| Transformer | 1.226 | 4.114 |
| LightGBM | 1.243 | 4.299 |

Rain is scored on the gauges' 08:30–08:30 window with IMD-trained models, out of fold for 2024–2025. In the 2026 hold-out QRNN (3.539) and the Transformer (3.548) were marginally ahead of EMOS (3.569). That difference is not significant (Holm p = 1).

For minimum temperature the neural models were significantly worse (Holm-adjusted p ≤ 0.003).

With 2.7 years of data and three models as inputs, the simple method generalises better. Being old is not a weakness: it is the standard reference that every new method must beat, and here none did.

### 4. Is 2.7 years enough?

It is the full archive that exists for all three models (ECMWF's open 0.25° archive starts in 2024).

**How we guarded against too few years:**
- blocked cross-validation with a 7-day buffer;
- a clean chronological hold-out: trained before 2026, tested on 2026, with the same conclusions;
- a rolling-origin test;
- all significance tests on daily means.

**What remains a limitation.** Year-to-year monsoon variability is barely sampled; it is the main limitation in the paper.

### 5. Is it really better than IMD's official forecast?

On identical cases at the stations (350 KAU bulletins, issued on 211 dates):

| Variable | Our error | Official error | Holm p |
|---|---|---|---|
| Max temperature | 1.40 °C | 2.40 °C | 0.41 (not significant) |
| Min temperature | 0.80 °C | 1.78 °C | 0.056 |
| Daily rain | 6.39 mm | 7.40 mm | 0.003 |

Heavy rain of 64.5 mm or more:
- the official forecast caught none of the 45 forecasts for the 31 heavy-rain station days;
- ours caught 13% (6 of 45), and 6 of its 7 warnings were correct.

**Context.** IMD's forecast is a single district value for planning. Ours adds probabilities for a particular place. We build on IMD's own gauge data; we don't replace IMD's warnings. The app tells farmers to always follow official IMD and KSDMA warnings.

### 6. Is it useful for farmers? What is the evidence?

**What is shown:**
- **Decisions verified as served.** When the app said "good day to spray", rain stayed under 5 mm on 91% of those days (93% in 2026). When it said wait, rain heavy enough to wash the spray off came on 59% of those days.
- **Decision value.** Relative economic value is 0.48 for spraying, 0.34 for top-dressing and 0.57 for harvest and drying (1 = a perfect forecast, 0 = no better than always or never acting).
- **Simulation.** The cost–loss simulation shows more value than the official forecast for spraying, drying and top-dressing at every cost ratio tested.

**How often should the model be retrained?** Not on a timetable. Refitting the served EMOS during 2026 made the maximum-temperature forecast worse under every schedule tested (quarterly, monthly, weekly, seasonal and a 365-day window; +0.04 to +0.21 °C CRPS, Holm p ≤ 0.001); only the 365-day window helped the minimum (−0.029 °C). So a refit is a candidate, and the registry replaces the served model only when the candidate passes a non-inferiority test on archived forecasts (`research/results/runs/cadence.json`, manuscript Section 4.7).

**What is not yet shown.** We have not measured benefit on real farms: yield, money or time saved. That needs a field study with farmers. The app already collects anonymous "Was this useful?" feedback, and the farmer interview guide and the decision-value study design are in `docs/field_study/`.

**The honest summary.** The project is valid as forecast science and decision verification. Its usefulness to farmers is supported by evidence, but not yet proven in the field.

### 7. Why should a farmer trust a percentage?

Because we checked what the percentages mean. When the forecast said about a 45% chance of a dry day, it was dry 42% of the time at the stations. The reliability diagrams are in the paper (Fig. 3).

The app puts this in plain words. For example: "When CropCast said a day was good for spraying, rain stayed under 5 mm on 9 of 10 such days."

Where the chances are not better than the usual weather for the date (heat days near 35 °C at Palakkad and Thrissur), the app says so.

### 8. Doesn't the AI advisor make things up?

**What the model sees.** It receives the verified forecast, the decisions, measured rain and sourced practice cards with each question. It is told to use only that data.

**What gets rejected.** Answers that name a pesticide product, give a dose not found in the data, or give weather numbers without data are discarded, and the built-in advisor answers instead.

**What is not yet done.** The AI's answers have not been systematically evaluated with experts; that is listed as future work. The forecast and decision results in the paper don't depend on the AI.

### 9. What is new?

1. A verified comparison of statistical and deep-learning post-processing at real Indian stations, against the official forecast farmers actually receive.
2. Evidence that the rain training truth (gauge-based rather than reanalysis) matters more than the method.
3. A point calibration that is adopted only where it verifies better: it helped temperature and hurt rain.
4. Verification of the farm decisions exactly as an app shows them, not just of the probabilities behind them.

The individual methods (EMOS, MOS, cost–loss) are established; the contribution is the verified combination, the honest negative results and the decision layer.

### 10. What are the limitations?

- A short record: 2.7 years.
- Three stations, and transfer to the other blocks is assumed.
- IMD gridded rain and the stations share gauges.
- Extreme rain amounts are underestimated.
- Heat days are no better than climatology at two stations.
- Decision value is simulated.
- No farmer study yet.
- Translations and advice texts await expert and native-speaker review.

All of these are stated in the paper.
