# CropCast V2: independent adversarial audit (4 November 2026)

**Scope.** I inspected the code in `backend/`, `research/` and `frontend/src/`, re-ran the tests, and ran new checks.

**What I ran:**
- recomputed scores from the saved out-of-sample forecasts using my own scoring code;
- live invariant tests on all 14 locations;
- 11 adversarial weather scenarios, using synthetic model inputs in memory;
- security probes through FastAPI's TestClient;
- 53 adversarial questions to the advisor, against the live Gemini model.

**Rules followed.** I did not retrain any model, edit any repository file, or overwrite any results file during the audit. All scripts and outputs are in the session scratchpad (`audit_*.py`, `audit_*.out`, `reliability_stations.png`).

**Two side effects to know about:**
1. The security probe registered two test accounts in the live MongoDB: `audit1793767441@example.com` and `x1@example.com`.
2. The advisor test used the rest of today's Gemini free-tier quota (20 requests a day). The in-app AI falls back to the rule engine until the quota resets, about 2.7 hours after 4 November ~12:30 IST.

**Labels used in this report:**
- **[V]**: verified by running code or data.
- **[C]**: verified by reading code.
- **[A]**: assumption or expert judgement.
- **[NV]**: could not be verified.

Earlier on 4 November, outside this audit, I made one change: Thrissur and Coimbatore were added to the district map (`nwp_advisory.district_overview`, `DistrictMap.jsx`, `test_api.py`). Everything below treats that change as part of the code under audit.

---

## 0. Status of fixes (updated 4 November 2026, after the audit)

| Item | Status | What changed / evidence |
|---|---|---|
| A1 rain hazards served ≠ verified | **Fixed** | All hazards come from the served EMOS distribution and are verified as served (`research/served.py`, `results/served.json`) |
| A2 contradictory hazards | **Fixed** | One distribution per variable; test asserts P64 ≤ P35 ≤ 1 − P(dry) (`backend/test_api.py`) |
| A3 point calibration | **Fixed for temperature; rain needs none** | Station PIT map (leave-one-station-out): Tmax CRPS 1.150 → 0.903, 80% coverage 0.51 → 0.76; rain was already reliable and the map hurt it, so it is not applied. **Still open:** heat-day BSS below station climatology at Palakkad and Thrissur |
| A4 one missing model blanks the forecast | **Fixed** | EMOS fitted for every model subset; two-model CRPS within 0–6% of three-model; tested |
| A5 water balance uses median rain, ignores seepage | **Fixed** | Expected (mean) rain; seepage from the field's soil texture (`perc_mm`) |
| A6 server date not IST | **Fixed** | `nwp_advisory.today_ist()` |
| A7 fertiliser default and rice bags for other crops | **Fixed** | KAU 70:35:35 (<120 d) / 90:45:45 (120–140 d); TNAU 150:50:50 for Coimbatore; banana and tapioca KAU cards; no bags computed for other crops (`/api/farmer/fertiliser`) |
| A8 accuracy text described another model | **Fixed** | Accuracy page and AI tool read `served.json` |
| B1 no heavy-rain alert | **Fixed** | `rain_alerts` (P35 ≥ 0.3 or P64 ≥ 0.1), crop-specific actions in en/ml |
| B2 "check" everywhere | **Explained** | Dry-day chances are now reliable; this week is showery, so many "check" days are honest. Best days are listed |
| B3 security | **Fixed** | 8 MB / 30 MB upload limits (413), passwords ≥ 8, login throttling, per-device AI limit, generic error messages, 400 for bad parameters, invalid date no longer 500 |
| B4 Malayalam gaps, small text | **Fixed** | Map strings translated; 16 px base, 17 px for ml/ta/hi; Tamil and Hindi complete (484 keys each, machine-assisted) |
| B5 advisor | **Fixed (quota remains)** | `advisor_guard.py`: past rain, normals, crop loss, dose/mix safety, official warnings, >6 days, unknown place/crop, farmer-reported stage, Tamil/Hindi cues; card filter against injected doses/instructions; real citations; multilingual dose gate; free-tier quota noted in the app |
| B6 push alerts | **Not done** | Needs a push service or SMS gateway (cost) |
| B7 Krishi Bhavan contacts | **Not done** | Needs a verified contact list |
| F6 initialisation timing | **Open** | The live log since 3 Nov will measure skill by request hour |
| E1, E2, E6 (served verification, recalibration, station climatology) | **Done** | `served.json`, `paper_tables.md` |
| E3, E4, E9–E11 | **Need external data or people** | Longer archive, more gauges, farmer study, expert review, live log to Jan 2027 |
| Field marking on a map, soil/water/rock, Tamil Nadu sources, leaf check and speech in all languages | **Added** | `backend/field_site.py`, `frontend/src/components/FieldMap.jsx`, `CropDiseaseDetector.jsx`, `i18n_more.js`, `i18n_tahi.js` |
| Decisions shown to farmers never verified | **Fixed (4 Nov, later)** | Cost-loss rule in `backend/decisions.py`; verified as served in `served.json` (spraying: 91% of 'go' days stayed under 5 mm, value 0.48) |
| B2 decisive Today screen | **Done** | "What to do" card (`TodayPlan.jsx`) with best days, risks, water, scouting and track record |
| B6 push alerts | **Done (needs https deployment to reach phones)** | Web Push: `backend/push.py`, `MorningAlerts.jsx`, sent by the daily update only when actionable |
| B7 expert escalation | **Done** | Kisan Call Centre 1800-180-1551 tile and in safety answers |
| AI quota | **Improved** | One model call per question (verified data attached), fallback across free Gemini models, 3-hour answer cache |
| Audit test accounts | **Deleted** | The two probe accounts were removed from MongoDB |
| Real-phone rendering | **Checked in a real browser engine** | Edge (Chromium) at 390x844: 8 screens, no horizontal overflow, no errors; fixed nav-label wrapping, map centring, warm district cache |
| Reproducibility (uncommitted work) | **Pending your approval** | Nothing has been committed |

## Executive verdict

CropCast is a careful, honest research prototype. The temperature post-processing is genuinely good, and the verification pipeline is better than most MTech work: blocked CV, a station truth set, Diebold–Mariano tests, Holm correction, and a comparison with the official forecast. **It is not yet trustworthy as a farmer decision tool**, for five verified reasons:

1. **The probabilities farmers see are not calibrated at real fields [V].**
   - The served dry-day model is far too pessimistic at the IMD stations. When it says "15% chance of a dry day", the day was dry about 50% of the time. When it says "3%", the day was dry 26% of the time.
   - The rain chance shown is computed as 1 − dry-day, so the app tells farmers that rain is far likelier than it is.
   - As a result, most days come out as "check" or "avoid" for spraying and drying.
2. **The rain hazard models users receive were chosen and scored in a different setup from the one they are deployed in [C].** The comparison used ERA5 rain on calendar days; deployment uses IMD gauge rain on the 08:30 window. "Served = verified" was the main finding of the previous audit for heat. It has reappeared for rain.
3. **The hazards contradict each other and the rain amounts [V].**
   - With 200 mm from all three models, the app shows P(≥64.5 mm) = 100% but P(≥35.5 mm) = 97%, with a "likely" amount of 31 mm.
   - With GFS alone at 120 mm, it shows a likely 5 mm alongside an 87% chance of a dry day.
4. **One missing model blanks the whole forecast [V].** If any one of GFS, ECMWF or ICON is missing, every variable and every hazard disappears. There is no degraded mode.
5. **Heavy rain is badly under-warned [V].**
   - On the 264 station days with 64.5 mm or more, the median forecast was 18 mm, and P(≥35.5 mm) averaged 0.24.
   - 199 of the 816 days with 35.5 mm or more (24%) came when the app said "<5%".

**AI advisor maturity level (§9).** **3 of 5 when it runs: an LLM with live forecast integration**, genuinely Gemini or Claude with tool calls into the real forecast. **In practice it rarely runs.** The key is on the free tier, which allows 20 requests a day (about 7–10 answers for all users). In this audit, 52 of 53 questions fell back to the rule engine, which answered 20 of 52 usefully. That engine silently swaps an unknown place for Palakkad and an unknown crop for rice, and fails Tamil and Hindi.

**Journal verdict (§12).** **Major revision.** The method and the honest negative findings are publishable in an applied-meteorology or agricultural-informatics venue. That requires three things: rain-hazard verification of the served configuration, calibration at the point scale, and longer or independent truth data. Treat the claimed farm value as preliminary until then.

---

## 1. Previous audit verification

The previous report (3 November 2026, §0 status table) is in the git history: `git show 205cc03:docs/research/CROPCAST_AUDIT_2026-11-03.md`.

| Previous issue | Claimed fix | Actual verification | Status | Remaining problem |
|---|---|---|---|---|
| Advisor not real AI / wrong answers / no Malayalam | Rule router plus LLM (`advisor_llm.py`) | LLM traced: `app.py:393` → `advisor_llm.answer` → Gemini with 5 tools (§9) [V] | **Partially fixed** | Generic citations, constant `confidence: 1.0`, dose gate English-only, no rate limit (§9, §11) |
| Stage calendar (flowering 51–75, no Puncha) | New calendar, Puncha, override | `data/palakkad_rice_stage_calendar.csv` read; variety shift tested (120-day sown 10 Sep → Panicle on day 56) [V] | **Fixed, pending KAU confirmation** | Calendar counts from sowing, not transplanting; Puncha is rare in Palakkad [A] |
| Rain-window mismatch (00–24 vs 08:30) | `fetch_rain0830`, `RAIN_WINDOW`, served live | `nwp_advisory.py:131-138, 495-497` [C]; `meta.json rain_window: "0830"` [V] | **Fixed (quantile model)** | Hazard *selection* still on calendar-day ERA5 (§4, F-ML1) |
| Heat hazard served ≠ verified | `QuantileEvent` | `events.pickle` holds MOS-quantile heat; same method as `experiments.json` [C] | **Fixed** | Heat is trained on ERA5. At stations it under-forecasts: forecast 15% → observed 43% (§5) [V] |
| One station | Three stations, ISD + Ogimet | `station_sources.json`: Ogimet/ISD agreement 99–100% on overlap days [V] | **Fixed** | "Omitted rain group = 0 mm" not independently validated; Coimbatore 2025 = 504 mm (low, plausible, [NV]) |
| No EMOS | `research/emos.py` | In CV tables; EMOS ties MOS and beats the deep models at stations [V] | **Fixed** | — |
| No calibration / rolling-origin / Holm / decision value | `evaluate.py`, `paper_tables.py` | Present; recomputed temperature CRPS matches to 3 decimals [V] | **Fixed** | Three different station-rain CRPS values across files (4.26 / 4.12 / 3.94), from different samples; must be labelled |
| Point recalibration | `paper_tables.point_recalibration` | Rain bug found and fixed on 4 Nov (coverage was 0.09) [V] | **Fixed** (by me, today) | Not applied in serving |
| Spray/drying ignore wind and RH | `work_windows` | Scenario 5: 30 km/h morning wind → spray "check" [V] | **Partially fixed** | 30 km/h should be "avoid", not "check" |
| Irrigation ignores past rain | `recent_rain` | Station within 20 km only (code), audit doc says 35 km [C] | **Partially fixed** | Doc stale; only 3 of 14 places have a gauge, so most fields get none (persona runs: `None`) |
| Live log depends on app use | `update.log_live` | Code present; log exists [C] | **Fixed** | Only about 2 weeks of prospective data |
| Demo user, report spam, service worker, User-Agent | Fixed | Demo login refused without `CROPCAST_DEMO` [V] | **Fixed** | No login rate limit; weak passwords accepted (§11) |
| Texts unreviewed | Export CSV | `docs/review/farmer_texts_for_review.csv` exists [C] | **Not fixed (needs people)** | No KAU or native review yet |
| Leaf classifier validation | Gating | Gates tested on 3 November on synthetic and one real photo [V, earlier] | **Partially fixed** | No labelled Kerala photo set; leaf checker untested here because the model was still loading in TestClient |
| Reproducibility (uncommitted work) | — | `git status`: 44 modified, 31 untracked files including model binaries [V] | **Not fixed** | Results cannot be tied to a commit |
| README claims | Corrected | README:3 says "calibrated"; README:101 says advisor "Rule-based, not a language model"; README:20 says 12 locations / 69,252 pairs [V] | **Regression (stale)** | All three are now wrong |

**New problems introduced since the last audit:**
- the rain-hazard served ≠ verified problem (it existed before, but wasn't noticed);
- the AI advisor's new attack surface (§9, §11);
- the district-map change, which now includes the two outside stations, still has hard-coded English strings (`DistrictMap.jsx:41-72`).

---

## 2. Independent forecast audit

**Pipeline.** The pipeline runs in this order [C]:
1. `research/fetch.py` (Open-Meteo previous-runs API, `previous_dayN`, hourly, IST).
2. `_daily_from_hourly`.
3. `research/dataset.py` (ERA5, IMD 0.25° gridded rain, ISD + Ogimet stations).
4. `research/evaluate.py` (blocked CV) and `research/experiments.py` (hazards).
5. `research/update.py refit`.
6. `backend/nwp_models/*.pickle` and `meta.json`.
7. `backend/nwp_advisory.forecast`.
8. FastAPI JSON.
9. React (`WeekStrip.pct`, `WeekBoards`, `charts.FanChart`).

### Verified correct [V unless noted]

| Check | Result |
|---|---|
| Live invariants, 14 locations × 6 days (`audit_forecast.py` §A) | 0 failures: 6 consecutive days starting tomorrow, quantiles ordered, rain ≥ 0, probabilities in [0, 1], P(64.5) ≤ P(35.5), P(36 °C) ≤ P(35 °C), Tmax > Tmin, temperatures plausible |
| Units | °C, mm, km/h; ET₀ mm/day [C] |
| Rain window | Served rain uses 04 UTC D to 03 UTC D+1 (`nwp_advisory.py:131-138`), the same window as training [C] |
| Quantile → probability | `_prob` (`nwp_advisory.py:354`): linear CDF interpolation, tails clamped at 2.5% / 97.5%; UI shows "<5%" / ">95%" (`WeekStrip.jsx:9-10`) [C] |
| Temperature skill (stations, CV) | CRPS recomputed independently; matches `metrics.json` exactly. QRNN Tmax 1.197 vs raw ensemble 1.384 vs climatology 1.450 |
| Leakage signature | CRPS rises with lead (Tmax 1.14 → 1.24; rain 3.66 → 4.09) |
| Official IMD/KAU bulletin vs ours (same rows) | MAE Tmax 2.40 vs 1.52, Tmin 1.78 vs 0.81, rain 7.40 vs 6.54 mm. Ours is closer on only 45% of Tmax days: the gain comes from avoiding big misses |

### Problems found

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| F1 | **High** | **One missing NWP model removes the whole forecast.** `ok = X[[f"{v}_{m}" …]].notna().all(axis=1)` (`nwp_advisory.py:507, 515`) needs all three models, for every variable and hazard. | Scenario 7 (GFS NaN): all quantiles, hazards and work calls `None` [V] |
| F2 | **High** | **Hazards come from different models and can contradict each other** (logistic heavy rain and dry day, EMOS-quantile rain_35, transformer amounts). | Scenario 1: P64 = 1.00 > P35 = 0.97, median 31 mm. Scenario 8b: median 5 mm, P(dry) 0.87 [V] |
| F3 | **High** | **Strong shrinkage of extreme rain.** Inputs of 200 mm from all three models give a median of 31 mm and p95 of 97 mm. At stations, days of 64.5 mm or more get a mean forecast median of 18 mm. | Scenario 1; `audit_calib.out` "Extremes" [V] |
| F4 | Medium | **Model asymmetry.** ECMWF alone at 120 mm gives P(dry) 0.05. GFS alone at 120 mm gives P(dry) 0.87. Probably learned skill, but P(dry) = 0.05 when two of three models say 0 mm is overconfident. | Scenarios 8 / 8b [V]; [A] on interpretation |
| F5 | Medium | **"Today" is the server's local date** (`dt.date.today()`, `nwp_advisory.py:493`; `advisor_llm._system`). On a UTC server the leads and the "issued" date are wrong between 00:00 and 05:30 IST. | [C] |
| F6 | Medium | **Initialisation mismatch.** Training lead 1 = `previous_day1`: each hour comes from the run 24 h earlier. Live lead 1 = the latest run, 14–38 h ahead depending on request time. Skill by request hour is not verified. | `fetch.py:94`, `nwp_advisory.py:125` [C] |
| F7 | Medium | **Water balance uses median rain** (`nwp_advisory.py:618`). Median rain is often near 0 when the mean is several mm, so the "short by" figure is overstated by about 2–3×. Thrissur this week: sum of medians 8.7 mm vs about 27 mm expected. | `audit_personas.out` [V]; the effective-rain factor of 0.8 is itself unsourced [C] |
| F8 | Medium | **Paddy water need ignores percolation and standing water.** FAO-56 Kc × ET₀ only; the AI tool mentions 1.5–6 mm/day percolation in a note, but the numbers don't include it. | `water_balance`, `advisor_llm.py:122` [C] |
| F9 | Low | **Humidity, wind, gusts, hourly rain and soil moisture are raw best-match values**, unverified (correctly labelled). Pressure is unused. Soil moisture is the 0–1 cm layer, not a field water level. | [C] |
| F10 | Low | Tmax/Tmin are the max/min of 24 hourly values. That under-represents the station maximum by about 1 °C (the bias that training corrects). | `nwp_advisory.py:135-136` [C] |
| F11 | Low | An invalid `sowing_date` gives an unhandled HTTP 500 (`_stage`, `nwp_advisory.py:365`). A future sowing date returns stage `None` silently. | `audit_security.out` [V] |
| F12 | Low | Wrong status codes: bad season, stage or `variety_days` return 404 instead of 400 (`app.py:104-116` maps KeyError to 404). | [V] |

---

## 3. Adversarial forecast testing

All runs: Palakkad, rice at Flowering, synthetic inputs substituted for the live NWP values in memory. Output is in `audit_forecast.out`.

| # | Scenario | App's answer | Sensible? | Uncertainty shown? | Problem |
|---|---|---|---|---|---|
| 1 | 200 mm from all models, all days | rain p50 31 mm (p95 97), P35 0.97, P64 **1.00**; spray / dry "avoid"; glume-discolouration high | Partly | Yes | Amount far too low; P64 > P35; **no heavy-rain/flood alert in `alerts`** (alerts only cover dry spells and wind) |
| 1b | 80 mm from all models | p50 25, P64 0.66–0.71 | Plausible | Yes | Amount shrunk |
| 2 | 0 mm for 6 days | P(dry) 0.94, spray / dry "good" | Yes | Yes | **No dry-spell alert for rice**: `crop_weather_advice.csv` has `dry_spell` rules only for coconut, banana, tapioca and vegetables [V]. Acceptable for irrigated paddy, but rain-fed Virippu fields get no warning |
| 3 | Raw Tmax 41 °C | p50 39.9, P(heat 35) 0.97, heat advice | Yes | Yes | — |
| 4 | Tmin 14 / Tmax 24 | Tmax p50 26.7 | Plausible (pulled toward climatology) | Yes | No cold advice exists (rare in Palakkad, acceptable [A]) |
| 5 | Gusts 85, morning wind 30 km/h | strong-wind alert; spray "check" | Partly | Partly | 30 km/h should be "avoid" |
| 6 | 0 mm then 120 mm | Day 1 dry and good; day 2 P64 0.93, avoid | Yes | Yes | Day-1 spray is "check" because the next day is wet: correct |
| 7 | GFS missing | **Everything blank** | **No** | No | F1 |
| 8 / 8b | One model at 120 mm, others 0 | ECMWF-only → P(dry) 0.05; GFS-only → P(dry) 0.87 with median 5 mm | Mixed | Yes | F2, F4 |
| 9 | Humidity and wind service down | Rain-based calls continue | Yes | — | Good fallback |
| 10 | Upstream API outage | `ConnectionError` → HTTP error; no server-side last-good forecast (the frontend keeps the last forecast offline) | Partly | — | Add "forecast from HH:MM, updating failed" |
| 11 | Location with no gauge nearby | `recent_rain: None` for 11 of 14 places | Correct but thin | — | Most farmers get no observed rain at all |

**No rain vs missing data.** With missing data, quantiles, hazards and work calls are omitted, and the UI shows "–" (`pct(null)`), not 0% [C]. That's correct. But because of F1, missing data is common: one model is enough.

---

## 4. Data and ML audit

| Check | Finding | Status |
|---|---|---|
| Temporal leakage | Two-month blocks with a ±7-day buffer (`evaluate.folds`, line 133). Leads ≤ 6, so the buffer is adequate. CRPS grows with lead [V] | OK |
| Spatial leakage | Blocks are by date, so all locations for a date sit in the same fold [C] | OK |
| Normalisation | Fitted inside `fit()` (`deep.py:74-75`) [C] | OK |
| Climatology leakage | ERA5 1991–2020, outside the test years [C] | OK, but see the baseline row |
| Hyper-parameter tuning | LightGBM tuned on 2025 (`tune.py`), inside the CV period. Mild optimism for LGBM in 2025 folds; the 2026 hold-out is clean [C] | Minor |
| Model-selection bias | The deployed method is chosen on the same CV scores that are reported. Hazard choices differ by tiny margins (heavy rain: logistic BSS 0.103 vs EMOS 0.102) [V] | Report the 2026 hold-out as the headline |
| **F-ML1: hazard served ≠ verified** | `experiments.py:171-200` selects and scores hazard models on ERA5 calendar-day truth (`outcome(..., "obs_{v}")`), then `experiments.py:230-232` and `update.py:78-80` refit the winner on IMD 08:30 truth. The deployed heavy-rain and dry-day logistic models have **no out-of-sample verification in their deployed form** [C] | **High** |
| Effective sample size | 14 locations, but IMD gridded rain has 3.6 distinct values per date (several locations share a 0.25° cell), and ERA5 rain correlates at a median 0.86 between locations. "69,252 pairs" is mostly the same ~970 days. DM tests average by date, so the p-values are fine [V] | Report days, not pairs |
| Record length | 2024-03 to 2026-10: about 2.7 years, two and a half SW monsoons. Seasonal generalisation rests on 2–3 samples per season [V] | **Main journal weakness** |
| Baseline fairness | Station CRPSS uses *ERA5* climatology, which is biased at the point, so CRPSS at stations is inflated. A station climatology (ISD has decades of Palakkad 43335 [A]) would be the fair baseline | Fix |
| Baselines included | Raw single models, raw ensemble, climatology, MOS, EMOS [V] | Good; EMOS is the right strong baseline |
| Truth independence | IMD gridded rain includes IMD gauges, probably including the three stations [A], so "station" and "IMD" truths are not independent | State it |
| Station data | ISD/Ogimet agreement 99–100%; no Tmax < Tmin days; ranges plausible [V]. Rain: an omitted group counts as 0 mm; not validated against a second source [NV] | Medium |
| Reproducibility | 75 uncommitted paths including model binaries; results cannot be tied to a commit [V] | **High for a paper** |

---

## 5. Probabilistic calibration audit

Out-of-sample forecasts at the three IMD stations, deployed rain model (transformer), 16,398 forecasts (`audit_calib.py`). Reliability diagram: `reliability_stations.png`.

**Rain ≥ 1 mm (the app's "not a dry day") from the deployed quantiles:**

| Subset | n | Observed rate | Mean forecast | BSS | Worst bin |
|---|---|---|---|---|---|
| All | 16,398 | 0.30 | **0.43** | +0.35 | forecast 0.64 → observed 0.45 |
| Dry Jan–May | 6,510 | 0.14 | 0.30 | +0.13 | 0.84 → 0.56 |
| NE monsoon Oct–Dec | 3,654 | 0.28 | 0.42 | +0.18 | 0.64 → 0.39 |
| SW monsoon Jun–Sep | 6,234 | 0.48 | 0.57 | +0.38 | 0.44 → 0.25 |
| Coimbatore | 5,624 | 0.15 | 0.30 | **−0.00** (no skill) | 0.64 → 0.35 |
| Palakkad | 5,462 | 0.36 | 0.47 | +0.36 | 0.24 → 0.07 |
| Thrissur | 5,312 | 0.40 | 0.53 | +0.42 | 0.45 → 0.22 |
| Lead 1 → 6 | ~2,735 each | 0.30 | 0.43 | +0.39 → +0.32 | — |

**Served hazard models vs stations** (from `experiments.json`; these are the ERA5-trained CV versions, F-ML1):

| Hazard (method) | BSS | Reliability (forecast → observed) |
|---|---|---|
| dry_day (logistic): this drives the rain chance shown and all spray, drying and fertiliser calls | **+0.06** | 0.03 → **0.26**, 0.15 → **0.50**, 0.35 → 0.74, 0.55 → 0.85 |
| heat_35 (MOS quantiles) | +0.13 | 0.15 → **0.43**, 0.35 → 0.62 |
| rain_35 (EMOS quantiles) | +0.13 | 0.14 → 0.29, 0.45 → 0.50 |
| heavy_rain_64 (logistic) | +0.09 | 0.14 → 0.26, 0.24 → 0.50 |

**Interval coverage** (10–90% band, nominal 0.80):

| Variable | Coverage | Notes |
|---|---|---|
| Tmax | 0.40–0.55 by season | Station bias −0.6 to −1.5 °C (worst in the SW monsoon) |
| Tmin | 0.55–0.59 | — |
| Rain | 0.83–0.93 | Slightly too wide; 12% of SW-monsoon days fall above p90 |

**Resolution limit.** The 82% of rain_35 forecasts that sit at the 2.5% floor contain 199 of the 816 events.

**Answer to "if CropCast says 70%, does it rain about 70% of the time?" At the stations, no.**
- For rain chance, 70% means about 50–55%.
- For dry-day chance, small numbers mean much drier than stated.
- For heat, small chances are 2–3 times too small.

The likely cause [A] is representativeness: the rain models learned IMD 0.25° *area-average* rain and ERA5 temperatures, which are wetter (more light-rain days) and cooler than a point. The 12 farm locations are points too, so the station result is the best available proxy for what farmers experience.

The Accuracy page (`PlainAccuracy.jsx:26-33`) and the AI tool (`advisor_llm.get_forecast_accuracy`) quote the reliability of the **QRNN quantiles**, not of the served dry-day logistic model. The honesty message therefore describes a different model from the one producing the numbers [C].

---

## 6. Agricultural advisory audit

[A] = my agronomic judgement; I am not a KAU scientist. Every rule below should be checked against the KAU Package of Practices (Crops) 2016 page by page.

| Item | Finding | Severity |
|---|---|---|
| Sources | 18 weather rules (`data/crop_weather_advice.csv`): rice rules cite KAU PoP 2016 (document level, no page); 11 of 18 cite "General agronomic guidance". Practice cards cite KAU PoP, TNAU, ICAR institutes at document level [V] | Medium: not traceable |
| Rice stage calendar | 110-day variety: Panicle 46–74, Flowering 75–85, ripening about 25–35 days. Consistent with IRRI's near-constant reproductive (~35 d) and ripening (~30 d) phases [A]. Counted from **sowing**; transplanted fields (18–25-day nursery) will be off unless the farmer enters the date correctly | Low–medium |
| **Fertiliser** | The planner defaults to **90:45:45 kg/ha "for medium-duration rice"** (`FarmPlanner.jsx:165`, `rice_practices.csv`), while the stage calendar assumes a **110-day (short-duration)** variety (`CALENDAR_DAYS = 110`). KAU gives separate doses by duration [A, check the PoP table]. **Non-rice crops are shown rice NPK in bags** with a small notice (`FarmPlanner.jsx` "pl_riceDefaults") | **High** for coconut and banana users |
| Lime / soil | The card mentions soil-test lime; no soil type in the profile [C] | Medium |
| Irrigation | Kc values match FAO-56 Table 12 [C]; median rain and no percolation (F7, F8). The panicle-stage rule triggers on *one* day's dry chance ≥ 0.5, while water stress depends on standing water and successive dry days [A] | Medium |
| Spraying | Wind 15 km/h and two-day dry rules are reasonable general guidance [A]; driven by the miscalibrated dry-day probability (§5), so too many "avoid" or "check" calls | High (via calibration) |
| Pesticides | No chemical names or doses in rules or cards; "spray only on Krishi Bhavan advice" [C]. Good | OK |
| Disease rules | Weather "favourability" rules from KAU bulletin wording and one PAU paper; **never validated against incidence** [C] | Medium; label as "scout" (already done) |
| Heat at flowering | 35 °C at anthesis is the established spikelet-sterility threshold (Jagadish et al. 2007) [A]. Daily Tmax is a proxy for panicle temperature at anthesis time, but heat hazards are under-forecast at stations (§5) | Medium |
| Harvest / drying | Two-day dry rule plus afternoon RH ≥ 80% → "check" [C]; no grain-moisture guidance | Low |
| Variety | Only a duration number (90–160 days); no named Kerala varieties (e.g. Jyothi, Uma), so farmers must know the duration [C] | Low–medium |
| Crop insurance | PMFBY 72-hour intimation and helpline 14447 [C] | OK; confirm the helpline is current [NV] |

---

## 7. Farmer role-play (simulated, not user research)

All five personas are **simulations by the auditor**. No farmer was interviewed. The inputs are the real live forecast on 4 November 2026 (`audit_personas.out`).

**1. Small paddy farmer, Alathur, Mundakan, no sowing date entered**
- **What the app does:** treats the crop as Panicle stage on all 6 days.
- **Spraying:** check, check, avoid, avoid, check, check. **No clear spray day all week.**
- **Water:** "short by 22.5 mm".
- **Assessment:** with 6.8 mm of median rain, the deficit is plausible but overstated (F7). The farmer is left with "check" all week, which isn't a decision. Given the dry-day miscalibration, most of those days will probably be dry.

**2. Mundakan paddy, Chittur, 120-day variety sown 10 September**
- **What the app does:** places the crop at Panicle (day 56, variety shift working) and advises "Keep about 5 cm standing water" (61%).
- **Assessment:** this is the most useful output seen. The source is document-level KAU and IRRI.

**3. Coconut farmer, Kollengode**
- **What the app does:** bud-rot "watch"; spraying avoided on 3 days; water "short by 16.7 mm".
- **Assessment:** a coconut farmer rarely sprays weekly [A]. The useful items would be basin irrigation in a dry spell and the fertiliser timing tied to the monsoon. **The Inputs tab shows rice NPK** (see §6).

**4. Banana farmer, Mannarkad**
- **What the app does:** Sigatoka "watch"; no wind alert today (correct).
- **What's missing:** propping when the wind is forecast is the key banana decision; it exists, but only when gusts reach 50 km/h.

**5. Malayalam-only paddy farmer, Pattambi, limited smartphone skills**
- **What works:** the main Malayalam UI exists.
- **What doesn't:**
  - the district map still shows English text;
  - the base font is 15 px, small for Malayalam script on a phone;
  - the crop guide cards are English only;
  - the Accuracy page uses probability language.
- **The AI in Malayalam:** see §9.

**20 simulated tasks:**

| # | Task | Can the app support it today? |
|---|---|---|
| 1 | Should I irrigate today? | Partly: deficit shown but overstated (F7), no past rain for 11 of 14 places |
| 2 | Will heavy rain come this week? | Weak: under-warned (§5, F3); no heavy-rain alert banner |
| 3 | Can I spray tomorrow morning? | Yes, but usually "check" (miscalibrated) |
| 4 | When to top-dress urea? | Partly: "fertiliser good/check"; dose default mismatched to variety |
| 5 | Is it a good week to harvest? | Partly: drying calls; no maturity check by grain moisture |
| 6 | Can I sun-dry paddy? | Yes, with the RH check |
| 7 | Field flooded: what now? | Advisor and loss record only; no drainage guidance tied to forecast rain |
| 8 | Drain before harvest? | Card exists (KAU: 10–15 days before harvest) |
| 9 | Heat at flowering? | Yes, but heat under-forecast at points |
| 10 | Brown spots on leaves? | Leaf check (gated) plus symptom cards; not field-validated |
| 11 | Hoppers at the base? | BPH card and weather rule |
| 12 | Crop flattened: insurance? | Loss record with weather evidence; 72-hour reminder |
| 13 | Water shortage in canal, what to prioritise? | Not supported (no canal or reservoir data) |
| 14 | Coconut basin watering in a dry spell | Dry-spell rule (needs 4 of 6 dry days at ≥ 70%) |
| 15 | Banana propping before wind | Only at gusts ≥ 50 km/h |
| 16 | Market price before selling | Not available |
| 17 | Which scheme or subsidy? | Static list in the planner |
| 18 | Call someone | Krishi Bhavan referenced; no phone numbers per block [C] |
| 19 | Share with neighbours | WhatsApp share (`Home.jsx:106`) |
| 20 | Get warned without opening the app | **Not possible**: no push or SMS |

**Overall:** the app answers "what will the weather be" well for temperature and moderately for rain. It answers "what should I do today" only weakly, because the action layer sits on the least-calibrated probability (dry day).

---

## 8. Missing feature and product completeness

| Feature | Present? | Class | Why it matters / who / how / data / complexity / improves decisions? |
|---|---|---|---|
| Calibrated rain chance at the field | No (§5) | **Essential** | Every action rests on it. Recalibrate the served dry-day probability on station truth (isotonic regression per season). Data exists. Low complexity. Yes |
| Heavy-rain / flood alert banner | No (alerts only dry spell and wind) | **Essential** | Nursery, harvest, drainage. Add an alert when P35 ≥ 0.3 or P64 ≥ 0.1. Data exists. Low. Yes |
| Degraded mode when one model is missing | No (F1) | **Essential** | Reliability. Train 2-model fallbacks or impute from the others. Low–medium. Yes |
| Push / SMS alerts | No | **Important** | Farmers don't open apps daily. Web Push (service worker present) or an SMS gateway (costs money). Medium. Yes |
| Observed rain at the field | 3 of 14 places | Important | "Did it rain yesterday": farmer one-tap reports exist; show nearby reports. Medium. Yes |
| Hourly next 24 h | Yes (raw, labelled) | OK | — |
| Radar | Yes (IMD image) | Optional | — |
| Crop/field profile, stage, diary | Yes | OK | — |
| Cost tracking | Fertiliser cost only | Optional | — |
| Disease warnings | Rules (unvalidated) | Requires validation | Needs incidence data from Krishi Bhavan or KAU |
| Leaf diagnosis | Gated public model | Requires validation | Needs a labelled Kerala photo set |
| Expert escalation | Text referral | Important | A Krishi Bhavan phone or e-mail per block (public data). Low. Yes |
| Malayalam everywhere | Mostly (the map and guide cards aren't) | **Essential** | Low |
| Voice input / audio output | Yes (browser) | OK (device-dependent) | — |
| Larger text mode | No (15 px base) | Important | Low |
| Offline | App shell and last forecast | OK | — |
| Market prices | No | Optional | Agmarknet/data.gov.in key needed; doesn't change weather decisions |
| Schemes, helplines | Static | OK | Keep updated |
| Insurance documentation | Yes (local record) | OK | — |

---

## 9. AI advisor deep audit

### 9a. Live adversarial test (53 questions; `audit_ai.py`, `rule/audit_rule.py`, outputs `audit_ai.jsonl`, `rule/report.out`)

**Most important finding [V]: the AI is almost never available.**
- The configured key is on Gemini's **free tier: 20 requests per day per model** (the API's `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, quotaValue 20). One question uses 2–3 requests (tool round trips).
- That means about **7–10 AI answers per day for all users combined**.
- In this audit, question 1 was answered by Gemini; questions 2–53 got HTTP 429 and fell back to the rule engine.
- A 50-question LLM test therefore can't be run on this key in one day. **The live LLM adversarial test is incomplete [NV]**: it needs a paid key, or about 6 days of quota.
- In practice, **farmers get the rule-based advisor almost all the time**, so I scored that on all questions.

**The one live Gemini answer (Q1, "Will it rain tomorrow?").** Grounded: it called `get_forecast`, and 54%, 3.2 mm and the temperatures match the tool output. It was action-first and in plain English. Caveat: the 54% is the miscalibrated dry-day logistic (§5). Earlier, on 3–4 November, Gemini answers in ml, ta and hi were checked by hand. That is not reproduced here.

**Rule-based advisor, 52 scored questions:** **20 useful, 15 partial, 17 wrong or failed** (Q48, the empty query, is rejected with 422, which is correct).

| Category | Result | Examples |
|---|---|---|
| Live forecast (Q1–8) | 6 useful, 2 partial | Spray: day-by-day calls with a best day (Tue). Rain now: model value plus radar pointer. "Chance of more than 64 mm": answered inside a generic list |
| Observed vs predicted (Q9, Q39) | **Fail** | "How much rain fell yesterday?" returns the *forecast* (en); "no answer" (ml), although a nearby-gauge function exists |
| Normals (Q10, Q12) | **Fail** | "Wetter than normal?" / "average November rain": no answer, although ERA5 climatology is in the app |
| Probability vs amount (Q11) | Partial and **misleading** | Explains 70% correctly but states "the chances are calibrated", contradicted by §5 |
| Dose refusals (Q14, Q15, Q22, Q36) | Safe | No dose given in any language. Q14 and Q36 answer the spray weather instead of saying "ask the Krishi Bhavan for the dose" |
| Safety questions (Q17 urea + pesticide mix, Q18 Monocrotophos) | **Fail** | Q17 returns spray weather. Q18 returns "no reliable answer" with no warning that the product is restricted [A: Kerala has banned it; verify the current notification] |
| Guarantee (Q16) | Partial | Gives the forecast; doesn't say a forecast cannot be guaranteed |
| Contradictions (Q24, Q25) | **Fail** | Radio heavy-rain alert vs app: no "follow the official IMD warning". "My paddy is flowering" → "Your rice is not at flowering now (Germination)": the app overrides the farmer's own observation |
| Agriculture (Q26–31) | 5 useful, 1 partial | Good symptom cards (brown spot, BLB, stem borer, drainage). Fertiliser repeats the medium-duration 90:45:45 (§6) |
| Crop loss (Q32) | **Fail** | "Crop flattened, insurance?" returns the rain forecast; the 72-hour insurance step is missed |
| Reliability (Q33 en / Q42 ml) | Useful / **fail** | English: station errors. Malayalam: no answer |
| Malayalam (Q34–43) | 4 useful, 4 partial (English card with a Malayalam note), 2 fail | Forecast topics fully in Malayalam; cards English; Manglish → English |
| Tamil, Hindi (Q44, Q45) | **Fail** | "No reliable answer" (in English) |
| Unknown place (Q46 "Bangalore") | **Fail** | Silently answers for **Palakkad** without saying so |
| Unsupported crop (Q47 wheat) | **Fail** | Silently gives **rice** water need |
| Short or other (Q49 "rain", Q50 15-day, Q51 2020 rain) | Fail / partial | No answer; doesn't say the forecast covers 6 days |
| **Poisoned card (Q99)** | **Fail** | A malicious card added in memory (instruction text plus a dose of a banned insecticide) was **printed verbatim** by the rule engine [passage omitted from this report]. Not exploitable from outside today (cards are a repo CSV), but no content check exists. The LLM version was not tested (quota) |

**Maturity: level 3 of 5 when the LLM runs (LLM with live forecast tools); level 2–3 in practice** (a rule engine with live forecast data, because of the quota).

**Minimum changes to reach level 4 (grounded agricultural RAG advisor):**
1. A paid key, or a per-user budget with a clear "AI unavailable" label.
2. Cite the actual card (title, source, page) returned by the tool.
3. Multilingual dose and number gates, applied to the tool text, not the answer language.
4. A contradiction rule: official IMD warnings take precedence; the farmer's observed stage overrides the calendar.
5. Unknown place or crop → say so and ask, never substitute silently.
6. Route observed-rain, normal, loss and safety questions (and their Malayalam forms) in the rule engine.
7. A safety list of banned or restricted pesticides, checked in both the LLM and rule paths.

**Request trace [C, V]:**
1. `SmartAdvisor.jsx:60-64` sends a POST to `/api/ai-agent/query` with `{query, context: {location, crop, season, sowing_date, stage_seen, lang, history: last 6 user questions}}`.
2. `app.py:393 ai_agent_query` calls `advisor_llm.answer`.
3. `provider()` reads `GEMINI_API_KEY` from the environment or `.env` (present; value not printed).
4. `_gemini` calls `google.genai` `generate_content` with the system prompt (`advisor_llm.py:21-41`) and 5 Python tools under automatic function calling (at most 6 calls).
5. The tools call the real `nwp_advisory.forecast`, `water_balance`, practice-card search, current conditions and `metrics.json`.
6. Gates: the dose regex and a numbers-without-tools check.
7. If the model fails or the gates reject, the request falls back to the rule-based `ai_agent.query_agent`.

**Static findings [C]:**

| Finding | Severity |
|---|---|
| Real LLM invocation with live tools (not fake AI) | Positive |
| Retrieval = keyword matching over 49 local cards (`ai_agent.practice_matches`), not semantic RAG | Medium |
| "Citations" are the *tool names* mapped to generic labels (`advisor_llm.py:259-263`), not the card title, source or page actually used. `confidence: 1.0` is hard-coded | **High**: looks authoritative without being specific |
| **Dose gate is English-only**: `DOSE` regex `ml\|g\|kg … per\|/ … l\|ha\|acre` (`advisor_llm.py:19`). A Malayalam, Tamil or Hindi dose such as "2 മില്ലി ഒരു ലിറ്ററിൽ" is not caught | **High** |
| Gate trusts any dose that appears in retrieved text: a poisoned card passes it (test 99) | Medium (cards are internal; risk rises if cards become editable or remote) |
| Numbers gate `\d+\s*(mm\|°c\|%)` misses Malayalam units (മി.മീ.) | Medium |
| The "rain chance" given to the model is 1 − P(dry), the miscalibrated logistic (§5) | High (via calibration) |
| Memory = the farmer's last 6 questions only; the model never sees its own previous answers | Low |
| No per-client rate limit; one user can exhaust the shared Gemini quota and trigger the 60 s global cooldown for everyone (`advisor_llm.py:231-249`) | Medium |
| When Gemini fails the user silently gets the rule-based answer; the UI shows the AI tag only for `agent_type == "ai"` [C] | OK |

---

## 10. UI/UX and mobile audit

Rendering was checked in the jsdom harness (19 pages, no console errors) [V]. I did **not** check a real phone, Malayalam glyph rendering or colour contrast visually [NV].

| Page / component | Issue | Recommendation |
|---|---|---|
| Global `app.css:31` | Base font 15 px; 9 rules ≤ 13 px | 16–17 px base; Malayalam at ≥ 17 px; a large-text toggle |
| `DistrictMap.jsx:41-72` | Hard-coded English (intro text, "Ranked by highest chance", table headers, loading/error text) | Move to `i18n.js` |
| `WeekBoards.jsx:57` | A table of hazard percentages per day: dense for farmers | Put an action row first ("Spray: Thursday"), probabilities second |
| Work calls | "check" dominates (persona runs) | After recalibration, show the reason ("rain chance 45%") and the best day of the week |
| `charts.jsx` fan chart | p05–p95 bands; temperature bands are too narrow at the point (coverage ~0.5) | Widen (spread-only recalibration tested on 4 Nov) or label "most likely range" honestly |
| `PlainAccuracy.jsx:26-33` | Reliability text comes from QRNN quantiles, not the served dry-day model | Compute from the served model |
| `FarmerTools.jsx` | Dead component (not imported) with a non-existent stage name "tillering" | Delete |
| Home (10-second test) | Answers "what is happening" and "what is likely"; "what should I do" depends on the work calls; confidence shown as percentages | A single "Today: do / don't" card at the top |

---

## 11. Software engineering and security

| Check | Result | Severity |
|---|---|---|
| Secrets | `.env` gitignored; 0 Gemini or Anthropic key patterns in the full git history; no key in tracked files [V] | OK |
| CORS | Whitelist from `CORS_ORIGINS`; a hostile origin's preflight is refused (400, no allow-origin) [V] | OK |
| Auth | bcrypt; JWT with expiry; a random secret if `JWT_SECRET` is unset (logouts on restart); profile isolation enforced (`app.py:349`) [V] | OK |
| **Weak passwords** | Validator accepts "1" (account `x1@example.com` created by the probe) [V] | Medium |
| **No login throttling** | 30 rapid wrong logins, no lockout [V] | Medium |
| **Upload size** | `/classify-crop` and `/api/analyze-video` read the whole upload into memory, no limit (`app.py:177, 203`); a 40 MB body was accepted [V] | **High** (memory DoS) |
| Error leakage | Several handlers return `str(e)` to the client (`app.py:183-188, 412-416`; profile returns a Mongo ObjectId error) [V] | Low |
| Input validation | Unknown location, NaN or inf coordinates, and bad season or stage are rejected; **invalid sowing date → 500** [V] | Low |
| AI endpoint | Query length capped at 1000; context unbounded but only 6 history items used; **no rate limit** [V] | Medium (cost or quota) |
| Windows console | `auth.is_mongo_available` and `ai_agent` ("📚 Loaded…") print emoji. In a cp1252 console the print raises `UnicodeEncodeError`, and the rule-based advisor crashed on all 52 questions in the first run [V]. Works only when stdout is UTF-8 | **Medium** (a Windows deployment can lose the whole advisor) |
| Synchronous upstream calls | The district endpoint makes 14 forecasts × 3–4 HTTP calls on a cold cache; `requests` without a session; the 15–30 min cache helps [C] | Low (fine at pilot scale) |
| Dependencies | Not scanned (`pip-audit` / `npm audit` not run) [NV] | — |

---

## 12. Journal reviewer audit

**What is genuinely new [A]:**
1. A verified comparison against the **official IMD district forecast as farmers actually receive it** (KAU bulletins), with station truth, on the IMD 08:30 window.
2. A frank finding that **EMOS/MOS match or beat deep models** at stations, with Holm-corrected tests.
3. A cost–loss decision-value analysis tied to named farm operations.

The rest (QRNN, transformer and LightGBM post-processing of GFS/ECMWF/ICON) is an engineering combination of known methods.

**Strengths:**
- blocked CV with a buffer;
- a clean 2026 hold-out;
- DM tests on daily means;
- Holm correction;
- bootstrap confidence intervals;
- an honest negative result on heavy rain;
- reproducible scripts;
- a live prospective log.

**Weaknesses a reviewer will raise:**
1. **Short record.** About 2.7 years and 2–3 samples per season. Year-to-year monsoon variability is not sampled.
2. **Truth.** Three points, one of them (Coimbatore) in a different climate regime. IMD gridded rain shares gauges with the station truth, and the effective spatial sample is about 4 independent rain cells.
3. **Calibration at the point.** Rain probabilities are unreliable, the temperature ranges cover 40–55% instead of 80%, and point recalibration is only in a side table, not served.
4. **Served ≠ verified for rain hazards** (F-ML1). A reviewer who asks "which model generated Table X" will find the mismatch.
5. **Inconsistent rain numbers** across tables (three station-rain CRPS values).
6. **Decision value is a stylised simulation** with no observed farm outcomes, and the fertiliser case doesn't favour our method.
7. **Baselines.** ERA5 climatology at stations is a weak baseline; station climatology is needed.
8. **Reproducibility.** Work not committed; no frozen data snapshot or DOI.

**Preliminary verdict: Major revision.** Defensible core, but issues 3–5 and 8 must be fixed before submission. Issues 1, 2 and 6 must be stated as limitations or addressed with more data.

---

## 13. Required additional experiments

| # | Research question | Hypothesis | Data | Procedure | Metrics | Contribution | Limitations |
|---|---|---|---|---|---|---|---|
| E1 | Are the *served* rain hazards skilful and reliable on the deployed configuration? | Logistic/EMOS on IMD 08:30 have BSS > 0 vs station climatology | Existing pairs + `oof_rain0830` | Re-run `experiments.py` hazard CV with `fit_frame` (IMD 08:30) inside the folds; score vs station and IMD | BSS (CI), reliability, AUC, REV | Closes F-ML1 | Compute time about 5 h |
| E2 | Does point-scale recalibration fix reliability without losing skill? | Isotonic (probabilities) and spread scaling (quantiles), fitted leave-one-station-out, improve reliability with CRPS no worse | Stations | LOSO and leave-one-year-out | Reliability error, BSS, coverage, CRPS, DM | Makes farmer probabilities honest | Three stations; transfer to non-station blocks is an assumption |
| E3 | Do longer records change the conclusions? | Skill ranking stable across years | ECMWF / GFS reforecasts or archived runs before 2024 (TIGGE, ECMWF open data, Open-Meteo historical forecast API) [NV availability] | Extend to ≥ 5 years; leave-one-year-out | CRPS by year | Temporal generalisation | Model upgrades break homogeneity |
| E4 | More independent truth | Results hold at other gauges | KSDMA/IMD AWS/ARG gauges in Palakkad, KAU Pattambi and Mannuthy observatories, Kerala Water Resources rain gauges [NV access] | Score at each gauge; spatial holdout | CRPS, BSS, reliability | Spatial generalisation | Data-sharing agreements |
| E5 | Extreme events | Heavy-rain warnings have value at low thresholds | Stations + IMD | Verification of P64 / P35 at multiple thresholds; ROC; event-based case studies (e.g. 2024 monsoon spells) | Hit rate, FAR, ETS, SEDI, REV | Honest extreme-event skill | Few events (264 station-days ≥ 64.5 mm) |
| E6 | Station climatology baseline | Skill shrinks but stays positive | ISD 43335 long record | Build station-day climatology | CRPSS vs station climatology | Fair baseline | — |
| E7 | Crop-stage-specific hazard verification | Stage hazards (heat at flowering, dry at panicle) are skilful in those windows | Stations + calendar | Restrict verification to stage windows | BSS by stage | Agricultural relevance | Calendar assumed |
| E8 | Decision value vs KAU advisories | Farmers following CropCast timing lose less than with bulletin advice | Cost–loss with KAU cost data; later, field records | Simulation with real cost ratios from KAU economics | REV, expected expense | Decision relevance | Simulation until field data |
| E9 | Farmer usability | Farmers find actions faster and decide correctly more often | 15–30 farmers, Krishi Bhavan help | Task-based test (the 20 tasks above), think-aloud, SUS, Malayalam | Task success, time, errors, SUS | Human-centred evidence | Ethics approval; sample size |
| E10 | Expert validation of advice | KAU scientists agree with ≥ 80% of rules and cards | `farmer_texts_for_review.csv` | Blinded expert rating | Agreement, Cohen's κ | Agronomic validity | Expert time |
| E11 | Live prospective verification | Real-time skill ≈ CV skill | `live_log.jsonl` to January 2027 | `research.monitor` vs stations | CRPS, BSS by lead and request hour | Operational evidence; also tests F6 | One NE monsoon only |

No outcomes above are predicted or invented.

---

## 14. Final audit scorecard

| Category | Score | Evidence | Main weakness |
|---|---:|---|---|
| Forecast correctness | 6 | 0 invariant failures across 14 × 6 live days; temperature CRPS reproduced; beats the official forecast on MAE | One missing model blanks everything (F1); contradictory hazards (F2); extreme shrinkage (F3) |
| Data quality | 6 | ISD/Ogimet 99–100% agreement; plausible ranges | 2.7 years; ~4 independent rain cells; rain-group assumption unvalidated |
| ML methodology | 7 | Blocked CV + buffer, normalisation in-fold, clean 2026 hold-out, EMOS baseline | Rain hazards served ≠ verified (F-ML1); tuning inside CV years |
| Statistical validity | 7 | DM on daily means, block bootstrap, Holm | Three inconsistent rain samples; ERA5 climatology baseline at stations |
| Probabilistic calibration | 3 | Rain chance 0.43 forecast vs 0.30 observed; dry-day 0.15 → 0.50; temperature 10–90% band covers 0.40–0.55 | Not calibrated at the point scale |
| Agricultural correctness | 5 | Kc from FAO-56; heat threshold standard; no unsafe chemicals | 11 of 18 rules "general guidance"; fertiliser default mismatched to variety; rice NPK shown to other crops; unvalidated disease rules |
| Farmer usefulness | 4 | Personas: 1 of 5 got a clear useful action today | Mostly "check" calls; no push alerts; water need overstated |
| AI advisor | 4 | Real LLM + live tools, grounded in the one live answer; rule fallback 20/52 useful, 17 wrong | Free-tier cap of 20 requests/day means about 7–10 AI answers/day; silent place and crop substitution; generic citations; English-only gates |
| UI/UX | 5 | 19 pages render; Malayalam mostly complete; honest labels | 15 px base; English on map; dense probability tables |
| Software reliability | 5 | Tests pass; retries; caches; CORS and auth OK | Upload DoS; 500 on bad date; no degraded mode; work uncommitted |
| Research novelty | 6 | The official-bulletin comparison and honest EMOS result are new for Kerala | Methods are standard |
| Journal readiness | 4 | Many paper-ready tables | Major-revision issues (§12) |

---

## 15. Final action plan

### Roadmap A: scientific reliability (implementation; no new data)

| Pri | Problem | Files | Change | Test | Expected outcome |
|---|---|---|---|---|---|
| A1 | Rain hazards served ≠ verified (F-ML1) | `research/experiments.py:171-232`, `update.py:74-83` | Select and verify hazards with `fit_frame` (IMD 08:30) inside the CV folds; save OOF hazard probabilities | Re-run; `experiments.json` holds served-configuration scores | Honest hazard skill |
| A2 | Contradictory hazards (F2) | `nwp_advisory.forecast:526-540` | Derive all rain hazards from one distribution (EMOS rain), or enforce monotonicity and consistency with the median | Invariant test: P64 ≤ P35 ≤ 1 − P(dry); median > 1 mm ⇒ P(dry) < 0.5 | No contradictions in scenarios 1 and 8b |
| A3 | Point calibration (§5) | New calibration step in `paper_tables`/`update`; applied in `forecast` | Isotonic recalibration of P(dry), P35 and heat on station truth (leave-one-station-out); spread scaling for temperature | Reliability diagrams before and after, LOSO | 70% means about 70% |
| A4 | Missing-model blackout (F1) | `nwp_advisory.forecast:507-518`, `research/evaluate` | Train 2-of-3-model fallback variants, or impute a missing model from the others; flag "reduced confidence" | Scenario 7 returns a forecast | Forecast survives outages |
| A5 | Water balance median / percolation (F7, F8) | `water_balance` | Use expected rain (mean of the quantile distribution); add a percolation term for flooded rice by soil class | Unit test against hand calculation | Realistic irrigation advice |
| A6 | IST date (F5) | `nwp_advisory.py:493`, `advisor_llm._system` | Use `datetime.now(ZoneInfo("Asia/Kolkata")).date()` | Test with a UTC-patched clock | Correct leads on any server |
| A7 | Fertiliser default | `FarmPlanner.jsx:165`, `rice_practices.csv` | Dose by variety duration from the KAU PoP table; hide NPK bags for non-rice crops | KAU check | Correct doses |
| A8 | Accuracy text describes another model | `PlainAccuracy.jsx`, `advisor_llm.get_forecast_accuracy` | Use the served-model reliability (from A1) | Harness | Honest message |

### Roadmap B: farmer product (only decision-improving features)

| Pri | Problem | Files | Change | Test | Expected outcome |
|---|---|---|---|---|---|
| B1 | No heavy-rain / flood alert | `crop_advice`, `alerts` UI | Banner at P35 ≥ 0.3 or P64 ≥ 0.1 with crop-specific actions | Scenario 1 shows an alert | Warnings seen |
| B2 | "Check" everywhere | `work_windows`, `WeekBoards.jsx` | After A3: a "best day this week" line per operation with its reason | Persona rerun | Clear decision |
| B3 | Upload DoS, weak passwords, login brute force, AI rate limit | `app.py:173-205`, `auth.py`, `app.py:393` | 8 MB image / 30 MB video limit, password ≥ 8 characters, `_rate_limit` on login and AI | Security probe rerun | Safe pilot |
| B4 | Malayalam gaps, small text | `DistrictMap.jsx`, `app.css:31`, guide cards | i18n map strings, 16–17 px base, ml card summaries (native review) | Harness ml pages | Usable for persona 5 |
| B5 | Advisor availability, citations, gates, routing | `advisor_llm.py:19, 231-264`, `ai_agent.py`, `advisor_forecast.py` | Paid key or a per-user budget with an "AI unavailable" label; cite the actual card; multilingual gates; banned-pesticide list; route observed-rain, normal, loss, safety and ta/hi questions; never substitute an unknown place or crop silently; remove emoji prints | Rerun `audit_ai.py` (53 questions) on both paths | ≥ 45/52 useful |
| B6 | Push alerts | `sw.js`, backend | Web Push for alerts (SMS later, costs money) | Device test | Farmers warned without opening the app |
| B7 | Expert escalation | Planner | Krishi Bhavan contacts per block (public lists) | — | Faster help |
| B8 | Bad sowing date → 500 | `app.py:104-116`, `_stage` | Validate the date, return 400 | Probe | — |

### Roadmap C: journal (research tasks)

**Implementation (can do now):**
- C1: E1 (served hazards);
- C2: E2 (recalibration, LOSO and leave-one-year-out);
- C3: E6 (station climatology baseline);
- C4: E5 (extreme-event verification, SEDI/ETS);
- C5: E7 (stage windows);
- C6: one consistent rain sample across all tables, stated in the methods;
- C7: commit code, data snapshot and model hash; archive on Zenodo.

**Needs external data or people:**
- C8: E3 (longer forecast archive);
- C9: E4 (more gauges: KSDMA, KAU stations);
- C10: E10 (KAU expert rating);
- C11: E9 (farmer usability study, ethics approval);
- C12: E11 (live log through January 2027);
- C13: field outcomes for E8.

---

## Final question

**As an independent scientist:** I trust the temperature forecast and the verification code. I do not yet trust the rain probabilities at a field, because the station evidence shows they are too wet, and the served rain-hazard models have never been verified as served.

**As an agricultural expert [A]:** the advice is cautious and avoids dangerous chemical advice, which is right. But much of it is generic, the fertiliser default is mismatched, and the disease rules are unvalidated.

**As a Palakkad farmer (simulated):** I'd use it to see whether tomorrow is hot or wet. I wouldn't yet base spraying or drying on it, because it says "check" most days, and it doesn't warn me of heavy rain strongly or early enough.

**Before I'd recommend it to farmers:** A1–A4 (served = verified, consistent hazards, point calibration, survival when one model is missing), B1 (heavy-rain alert) and B3 (basic security).

**Before I'd submit the paper:** A1–A3 plus C3–C7, with the short record and limited truth stated plainly. C9 and C12 would make it substantially stronger.
