# CropCast independent audit — 3 November 2026

Scope: the whole repository as it stands on 2026-11-03 (56 uncommitted files on top of commit `0089022`). Nothing was
changed for this audit except this file; the full re-evaluation that the new code needs was deliberately **not** run.

How evidence was gathered (so each finding can be re-checked):
- code reading (file and line references below);
- `backend/test_api.py` (passes) and the jsdom UI harness (all 19 page mounts pass, no console errors);
- 34 advisor questions sent through the real FastAPI app in-process, with the live log redirected to a temp file
  (transcript: scratchpad `advisor30.txt`; reproduced in §10);
- the result files `research/results/metrics.json`, `experiments.json`, `rain_truth.json` (30 Oct 2026 run, 12
  locations, one station);
- the decoded station data (NOAA ISD and Ogimet SYNOP) and 350 parsed KAU agromet bulletins.

Labels used: **[Verified]** = checked in code/data/test output; **[Assumption]** = my judgement, not tested;
**[Recommendation]** = proposed change.

---

## 0. Status of fixes (updated 2026-11-04)

| Audit item | Status | Where |
|---|---|---|
| Advisor answers the wrong question / "Healthy" to symptoms / no Malayalam | **Fixed** (rule-based): forecast topics routed to the verified forecast (`backend/advisor_forecast.py`); symptom answers list possible causes; Malayalam cue words, Malayalam answers for forecast topics; regression tests in `test_api.py`. 34-question rerun: 30 useful (was 12) | `ai_agent.py`, `advisor_forecast.py` |
| Stage calendar (flowering days 51–75, no Puncha) | **Fixed**, pending KAU confirmation: Germination 1–20, Vegetative 21–45, Panicle 46–74, Flowering 75–85, Grain filling 86–102, Maturity 103–110; Puncha added; usual sowing 1 May / 15 Sep / 15 Dec; farmer stage override | `data/palakkad_rice_stage_calendar.csv`, `nwp_advisory.py`, field bar |
| Rain-day window mismatch | **Fixed in code and data**: NWP rain on 08:30–08:30 IST (`fetch_rain0830`), IMD-trained rain model on that window (`config.RAIN_WINDOW`), served the same way live; takes effect after the re-run | `fetch.py`, `evaluate.fit_frame`, `rain_truth.py`, `nwp_advisory._fetch_uncached` |
| Heat hazard served ≠ verified | **Fixed in code**; deployed by the re-run | `experiments.QuantileEvent` |
| One station | **Fixed in data**: three stations, NOAA ISD + Ogimet to the present; per-station tables | `fetch_ogimet`, `dataset.ogimet_obs` |
| No EMOS | **Added** | `research/emos.py` |
| No sharpness / calibration / rolling-origin / Holm / block sensitivity / decision value | **Added** | `evaluate.py`, `paper_tables.py` |
| Spray and drying ignore wind and humidity; no wind alerts | **Fixed** (raw-model wind, labelled) | `work_windows`, `wind_alerts` |
| "Irrigate today" ignores past rain | **Fixed** where an IMD station is within 35 km | `recent_rain` |
| Live log depends on app use | **Fixed**: one scheduled forecast per location per day, full distribution and model version | `update.log_live`, `monitor.py` |
| Demo user, report spam, stale service worker, User-Agent | **Fixed** | `auth.py`, `farmer_tools.py`, `sw.js`, `fetch_bulletins.py` |
| Texts without page-level sources; Malayalam unreviewed | **Prepared for review** (`docs/review/farmer_texts_for_review.csv`); needs a KAU scientist and a native reviewer | — |
| LLM advisor | **Not done** (needs your decision and an API key) | — |
| Leaf classifier validation, farmer study, commit of the work | **Not done** (need data, participants, your approval) | — |

## 1. Executive summary

**Would a Palakkad farmer trust it enough to act?** For a few decisions, yes. The decisions are: is it a good day to
spray or put fertiliser, is heavy rain coming, and is this week hotter than usual. The temperature forecast is
measurably better than the raw global models at a real IMD station. The work-day calls come from verified
probabilities.

For several other things, it should not be trusted yet:

- **The "AI advisor".** It is a keyword router, not an AI. It answered only 12 of 34 realistic questions usefully.
  Some of its wrong answers look authoritative, and it understands no Malayalam even though the UI invites
  Malayalam speech.
- **The rice stage dates.** The calendar puts "flowering" at days 51–75 of a 110-day crop. Physiologically, heading
  and anthesis come about 30 days before maturity, so the stage-specific warnings land on the wrong weeks.
- **Wind and lodging.** They are not forecast at all.

**Would an independent reviewer trust the evidence?** Not yet. Three things are missing in the current results:

1. **Real observations.** The headline numbers are against ERA5. Station verification is one station over about 500
   days.
2. **The standard benchmark (EMOS).** Most of the ML gain is already achieved by linear MOS: station Tmax CRPSS is
   20.9% for MOS against 24.4% for QRNN.
3. **A matching rain-day window.** Forecasts are scored on calendar days (00–24 IST) against gauge and IMD
   rainfall, which are 08:30–08:30 IST totals.

The code for fixes 1 and 2 is written but not yet run. Fix 3 is not written. One verified result is genuinely
publishable: the rain "truth" experiment, in which training on IMD gauge rain beats training on ERA5 at the gauge.

**Readiness.** Not ready for submission. It could suit a regional journal after the planned re-run and the CRITICAL
fixes. It could suit a good applied-meteorology journal after multi-station verification, the official-forecast
comparison on matched windows, and one season of prospective (real-time) verification.

---

## 2. Overall project health

| Area | State |
|---|---|
| Forecast pipeline (fetch → pairs → CV → deploy → serve) | Sound design, automated daily, atomic writes, tested. **Good.** |
| Scientific evaluation | Careful in places (blocked CV, DM tests, truth comparison), but under-observed and with three methodological gaps (§3, §5). |
| Farmer app | Wide feature set and real data; several features answer the question only partly (§7). |
| Advisor | Rule-based; weak; misleading "AI" and language claims (§10). |
| Agronomy | Stage calendar wrong for flowering; several texts lack specific sources (§8). |
| Reproducibility | **At risk.** 56 uncommitted files, including retrained model binaries; results on disk do not match the current code. |

## 2b. Feature verification

"Works" here means exercised by `test_api.py`, the UI harness or the advisor run on 2026-11-03. Device-dependent
features were not tested on real phones.

| Feature | UI | Backend | Actually works | Class | Issues |
|---|---|---|---|---|---|
| Six-day probabilistic forecast | Yes | `/api/forecast/*` | Yes (tests: quantiles ordered, probabilities in range) | Fully implemented | Rain-day window (§3.1); intervals too narrow at a point (§3.2) |
| Crop-stage advisories | Yes | `crop_advice`, `data/crop_weather_advice.csv` | Yes | Partial | Stage calendar wrong for flowering (§8) |
| "AI" advisor | Yes | `/api/ai-agent/query` | 12 of 34 questions answered usefully | Partial; **rule-based, not AI** | §10 |
| Voice questions | Yes (Web Speech API) | — | Speech becomes text in the browser; **Malayalam text is not understood** by the advisor | Partial, misleading text | §10, §11 |
| Listen (text-to-speech) | Yes | — | Needs the phone's ml-IN voice; the app explains if it is missing | Fully (device-dependent) | |
| Leaf disease check | Yes | `/classify-crop`; model loaded (`/api/health`) | Runs | Partial | 3 rice classes, public model, not validated on Kerala photos, colour heuristic |
| Weather alerts | In-app only | Yes | Yes | Partial | No push or SMS |
| Field-work days (spray, fertiliser, drying) | Yes | `work_windows` (tested) | Yes | Fully, incomplete criteria | Ignores wind, humidity, sunshine |
| Crop water balance | Yes | `/api/water` (tested) | Yes | Fully | Forward-looking only; no past rain or water level |
| Pest and disease information | Yes | `/api/farmer/practices` (tested) | Yes | Fully | Static cards; good sourcing for rice, weaker for other crops |
| Disease-favourable weather | Yes | `disease_risk` (tested) | Yes | Partial | Rules never validated against incidence |
| Farm planner | Yes (rebuilt 2026-11-03) | Calendar, water | Yes (harness) | Fully | Texts I wrote lack page-level KAU sources |
| District map | Yes | `/api/forecast/district` (tested) | Yes | Fully | |
| Crop-loss record (PMFBY) | Yes | `/api/farmer/loss-report` | Stores a local record with weather evidence | Partial (honest) | Not sent to any insurer; the UI says to call 14447 |
| Next 24 hours | Yes | `/api/weather/hourly` (tested) | Yes | Fully | Raw model, labelled |
| Rain radar | Yes | IMD image | Depends on the IMD site | Fully (external) | |
| "Raining at my field" reports | Yes | Yes | Yes | Partial | No authentication or rate limit |
| Languages | Yes | `advice_ml` | en and ml: 252 keys; ta and hi: 66 keys | Partial | Malayalam not native-reviewed |
| Offline | Yes | Service worker + localStorage | App shell and last forecast | Partial | Cache-first `index.html`; dead sync and push stubs |
| WhatsApp | Share button | — | Opens a wa.me share | Fully (as share) | Not an alert system |
| Push notifications | Service-worker handler | None | No | Not implemented (dead code) | |
| Market prices | Removed | Removed | — | Not implemented | Needs a data.gov.in key |
| Accuracy page | Yes | `/api/research/*` | Yes (crash fixed) | Fully | Shows the 30 Oct results |
| Accounts and profile | Yes | `auth.py` | Works; in-memory without MongoDB | Partial | Demo user with a known password; users lost on restart |
| Farm diary | Yes | Local only | Yes | Fully | Kept on the phone only, by design |
| Live forecast log and monitor | — | `update.log_live`, `research.monitor` | Yes, from 2026-11-03 | Fully (new) | Too short to report |

No hard-coded predictions or fake loading states were found in the forecast path. The forecast numbers come from the
trained models on live Open-Meteo input. The dead code is the empty `syncData()` and the push handler in `sw.js`.

---

## 3. Forecast scientific correctness

### 3.1 Numerical correctness [Verified unless stated]

| Check | Finding |
|---|---|
| Units | °C and mm throughout (Open-Meteo defaults); no °F anywhere; ET₀ mm/day. Hourly rain is mm per hour, labelled per hour. OK. |
| Local day | Every Open-Meteo call uses `timezone=Asia/Kolkata` (`research/fetch.py`, `backend/nwp_advisory.py` lines 113–508). Daily values aggregate 00–24 IST, and a day counts only with all 24 hours present (`_daily_from_hourly`). OK. |
| **Rain-day window** | **Problem.** Forecasts and ERA5 rain are 00–24 IST. Gauge rain and IMD gridded rain are 24 h totals ending 08:30 IST, assigned to the previous day (`research/dataset.py` `station_obs`, `imd_rain`). Only 15.5 of the 24 hours overlap. The IMD bulletin forecast is also an 08:30–08:30 total ("valid till 08:30 IST"). |
| Temperature windows | Station Tmax is the 12 UTC (17:30 IST) report, assigned to the same day. Tmin is the 03 UTC report, assigned to the same day. Consistent with a calendar-day forecast (the night minimum falls before 08:30). OK. |
| Lead time | `lead n` = the run made n days before the valid day (Open-Meteo `previous_dayN`). Live serving uses `(date − today)` in 1–6. Consistent. OK. |
| Quantiles | Non-crossing by construction (cumulative softplus head in `research/deep.py`; `np.sort` in LGBM/MOS; EMOS analytic). Rain is clipped at 0. `test_api.check_forecast` asserts sorted, finite, rain ≥ 0, Tmax p50 > Tmin p50. OK. |
| Probabilities | In [0, 1] (asserted in tests). Quantile-derived probabilities cannot go below 2.5% or above 97.5%; the UI shows these as "<5%" / ">95%" rather than false precision. OK. |
| Missing values | Days with a missing model are dropped from training. In serving, a variable is shown only when all three models are present. OK. |
| Frontend = backend | The UI harness renders real API fixtures; the displayed medians and percentages are the backend values (`WeekStrip.pct`). OK. |
| Humidity, wind, pressure | Not post-processed or verified. RH max/min come from the raw Open-Meteo forecast (used for the disease rules). Wind appears only in current conditions. Pressure is not used. |
| Soil moisture | Raw model 0–1 cm value, shown only in the advisor text. It is not a field water level. |
| **Served = verified?** | **Problem.** `meta.json` lists heat_35 and heat_36 as `mos_quantiles`, but `events.pickle` holds no model for them. The backend therefore falls back to the deployed QRNN quantiles (`nwp_advisory.forecast`, `elif v in day["quantiles"]`). The README's heat BSS (0.31 / 0.36, MOS) describes a model that users do not receive. Fixed in code on 2026-11-03 (`QuantileEvent`, `SERVED`), not yet deployed. |

### 3.2 Forecast versus observations (current results, 30 Oct run) [Verified]

Station Palakkad (WMO 43335), 2024-03 to 2025-08, out-of-fold, about 500 days:

| Var | QRNN MAE | Best raw (ICON) MAE | Raw 3-model mean MAE | Climatology MAE | QRNN CRPSS vs clim | 90% interval coverage |
|---|---|---|---|---|---|---|
| Tmax | 1.39 °C | 1.68 | 1.59 | 1.86 | 24.4% | **0.69** |
| Tmin | 0.81 °C | 0.92 | 1.17 | 0.96 | 13.1% | **0.69** |
| Rain (ERA5-trained) | 6.62 mm | 7.51 | 6.82 | 7.40 | 15.1% | **0.73** |

What these show:
- Temperature is a real, clear improvement over every raw model. Fair comparison is by median MAE, because CRPS of a
  single-value forecast equals its MAE: 12–17% lower error than the raw mean.
- Rain is improved but still poorly calibrated at a point.
- Uncertainty ranges are too narrow at a point: 69–73% coverage instead of 90%.

Clean forward test: trained to 2025, tested Jan–Oct 2026, against ERA5 only. CRPSS was Tmax 32.4%, Tmin 23.1% and
rain 12.7–15%. This holds forward in time, but against ERA5.

**Is the model learning ERA5 rather than weather?** Partly, for rain; mostly not, for temperature. The evidence:
- ERA5 rain correlates only r = 0.38 with the gauge, against 0.79 for IMD gridded rain. Models trained on IMD rain beat
  ERA5-trained ones at the gauge (QRNN 5.155 against 5.301 CRPS, p = 0.03; `rain_truth.json`).
- Against NASA POWER, the temperature gains vanish (QRNN Tmax −3%). POWER is a coarse 0.5° grid, so that is a weak
  test. The station test is the decisive one: Tmax CRPSS falls from 28.7% (ERA5) to 24.4% (station), but survives.

**Not yet reported** (needed by reviewers):
- correlation and R²;
- critical success index (CSI);
- interval width (sharpness);
- per-season scores;
- per-location scores against ERA5.

Per-station scores are coded but not yet run.

### 3.3 Hazards (station) [Verified]

| Hazard | Station event-days | Best BSS at station | Same hazard vs ERA5 | Reading |
|---|---|---|---|---|
| Heavy rain ≥ 64.5 mm | about 6 days (36 event-rows over 6 leads) | 0.10 (logistic) | 0.10 | **Too few events to conclude anything.** |
| Rain ≥ 35.5 mm | about 33 days | 0.22 (logistic) | 0.19 | Plausible skill; needs a confidence interval. |
| Heat ≥ 35 °C | about 159 days | 0.08 (MOS) | 0.31 | **Most of the ERA5 skill disappears at the station.** |
| Heat ≥ 36 °C | about 136 days | 0.18 (QRNN quantiles) | 0.36 | Real but halved. |
| Dry day | about 291 days | 0.06 (QRNN quantiles) | 0.25 | Weak at the station. |

---

## 4. Dataset and data-quality audit [Verified]

- **Pairs:** 69,540 rows, 12 locations, 2024-03-01 to 2026-10-27. Sreekrishnapuram was dropped as a grid-cell
  duplicate of Alathur (`dataset.py`). Several remaining locations still share one model's grid cell, so the 12
  locations are far from 12 independent samples.
- **Station truth:** NOAA ISD ends 2025-08-24. The Ogimet SYNOP decoder (added 2026-11-03) agrees with ISD on 98–100%
  of overlapping days for Tmax, Tmin and rain at all three stations (about 220 days each; wet-day r = 0.998–1.0). It
  extends the stations to the present: Palakkad, Thrissur and Coimbatore, Jan 2025 to Nov 2026, with rain decoded on
  95–97% of days. Not yet used in any result.
- **Precipitation coding:** IMD sends 24 h rain at 03 UTC as `6RRR/`. A missing group with iR = 3 means 0 mm. Both are
  verified against ISD.
- **IMD gridded rain** is published a year late (2024–2025 available). It very likely includes the Palakkad gauge
  itself, so "IMD-trained beats ERA5-trained at the gauge" is **not a fully independent test**. Rerunning it at
  Coimbatore and Thrissur also shares that limitation. Leave-the-station-out IMD regridding is impossible with public
  data.
- **Official forecasts:** 350 KAU bulletins with a readable table (Palakkad 208, Thrissur 142, Aug 2024 – Oct 2026).
  Early-2024 bulletins carry the table as an image and are excluded. Some bulletins contain obviously swapped columns
  (wind speed 90 / 360 km/h in the 2025-12-02 edition), so the official data need a sanity filter.
- **Meteostat** was rejected correctly: its Palakkad rain is model output.
- **My own error to fix:** the bulletin crawler's User-Agent says "MTech, NIT Calicut". I wrote that without
  confirming your institution. Replace it with the true affiliation or remove it.

## 5. ML methodology and leakage audit

| Check | Result |
|---|---|
| Temporal leakage | **None found.** Two-month test blocks; training excludes ±7 days, which is more than the maximum lead of 6, so no training forecast shares a valid day or initialisation with a test day (`evaluate.folds`). [Verified] |
| Spatial leakage | **None found.** Blocks are by date across all locations, so the same day at another location is never in training. [Verified] |
| Preprocessing leakage | **None.** Scalers are fitted inside `fit()` on training rows only (`deep.py` lines 74–76; EMOS, MOS, LGBM unscaled). [Verified] |
| Climatology leakage | **None.** ERA5 1991–2020 does not overlap the 2024+ test period. [Verified] |
| Target leakage | **None.** Features are forecasts, static geography, day-of-year and climatology only. [Verified] |
| Duplicates | Grid-cell duplicate dropped; `drop_duplicates` on keys. [Verified] |
| Hyperparameter tuning on test data | **Yes, mild.** LightGBM settings were chosen on 2025 data, which lies inside the CV (`tuning.json`). Neural hyperparameters (25 epochs, 64 units, lr 2e-3) are fixed constants of undocumented origin. The 2026 hold-out is clean. [Verified] |
| Model selection optimism | The "best" of 4–5 methods is picked on CV and then reported: a small upward bias. Report the pre-registered QRNN and the clean 2026 hold-out as headline numbers. [Assumption] |
| Blocked CV uses the future | Yes: training includes data after the test block. This is standard for CV but not operational. The chronological 2026 test covers it. [Verified] |
| Sample dependence | Handled for significance: DM and bootstrap run on **daily means** across locations and leads. A 7-day block may be short for monsoon spells; test 14 and 30 days. [Verified / Recommendation] |
| Operational validity | Deployed models are retrained weekly on all data, and rain trains on IMD with a 1-year lag. A strictly chronological rolling-origin evaluation (train to month m, test month m+1) has not been done. [Recommendation] |

## 6. Statistical validation

- **Diebold–Mariano.** Newey–West variance with lag 7 on daily mean loss differences is appropriate. **No
  multiple-comparison correction** is applied across dozens of tests. Apply Holm–Bonferroni; most p-values are tiny and
  will survive. [Verified / Recommendation]
- **Confidence intervals.** Present for CRPS differences. For BSS they are added in code (`metrics.bss_ci`) but not
  yet in any result. [Verified]
- **Calibration.** Reliability bins exist for events. PIT histograms for the quantile forecasts are missing, as is
  sharpness (mean 90% interval width). [Verified]
- **Baselines.**
  - Present: climatology, three raw models, raw ensemble, linear MOS.
  - **EMOS is missing from all current results.** It is implemented: NGR for temperature, censored logistic on √rain.
    On a test split it tied MOS for temperature and beat MOS for rain (2.59 against 3.08 CRPS).
  - A true ensemble raw baseline (ECMWF ENS / GEFS) is missing. The "raw ensemble" is three deterministic models,
    which flatters post-processing on spread.
- **Misleading interpretations to remove:**
  - CRPSS of raw single models against climatology is negative partly because a single value cannot express
    uncertainty. Always add the MAE comparison.
  - "Heavy-rain skill 0.10" should never appear without its event count (about 6 station days).

## 7. Farmer-perspective usability audit

Scenarios A–J are traced through the UI and the advisor (rice farmer in Palakkad, Mundakan sown 10 Sep, 120-day
variety, unless stated):

| Scenario | Where the farmer finds it | Understandable / actionable | Crop and stage aware | Uncertainty shown | Malayalam | Verdict |
|---|---|---|---|---|---|---|
| A. Rain tomorrow: irrigate today? | Home "today" message; Planner "Do you need to water this week?" | Weekly total, not a today decision. Past rain and the field's water level are not considered. | Partly | Rain chance per day: yes | UI yes | **Partial** |
| B. Heavy rain in 2 days at flowering | Week page advice, home alerts | Generic "strengthen bunds" rule. No flowering-specific rain advice. Stage dates are wrong (§8). | Stage wrong | Yes | Yes | **Partial / unreliable** |
| C. Spray tomorrow? | "Field work this week" board, "Best day to spray" | Clear good / check / avoid | Not crop-specific; ignores wind and leaf wetness | Implicit | Yes | **Works, scientifically incomplete** |
| D. Dry harvested paddy tomorrow? | Same board, "Harvest and drying" | Clear | Rice only by label | Implicit | Yes | **Works; based on rain only (no humidity, sunshine or wind)** |
| E. No rain for 4 days: irrigate? | Dry-spell alert; water tab | Forward-looking only; ignores the past 4 days | Partly | Yes | Yes | **Partial** |
| F. Brown spots on leaves | Leaf check (has brown spot); advisor brown-spot card (English) | Yes, good KAU-based card | Rice | Classifier probability | Advisor no | **Partial** (classifier unvalidated on field photos) |
| G. Strong wind and heavy rain | Heavy-rain alert only | No wind forecast or lodging risk | No | n/a | n/a | **Not implemented** |
| H. Fertiliser: rain after application? | Work board "Fertiliser" | Clear | No | Implicit | Yes | **Works** (advisor answers a different question) |
| I. Nursery stage weather | "Germination" stage advice | The nursery and transplanting phases of transplanted rice are not modelled | Coarse | Yes | Yes | **Partial** |
| J. Coconut farmer | Crop selector: coconut advice (3 rules), bud-rot risk, water, practices | Useful but thin | Yes | Yes | Yes | **Partial, honest** |

No scenario explains **what happens if the warning is ignored**. Very few offer an alternative action. A farmer cannot
enter the stage they actually see in the field; it is computed from the sowing date only.

**Practical questions CropCast cannot answer today:**
- risk of lodging;
- wind-safe spray windows;
- whether to drain now, based on current standing water;
- nursery suitability;
- whether it rained at my field yesterday (there is no observed past rain);
- what to do if the forecast changes;
- the price of paddy.

## 8. Agricultural correctness audit

| Item | Evidence | Finding |
|---|---|---|
| **Stage calendar** | `data/palakkad_rice_stage_calendar.csv` | Germination 1–15, Vegetative 16–50, **Flowering 51–75**, Grain filling 76–100, Maturity 101–110, **identical for Virippu and Mundakan**. Rice physiology (IRRI; KAU teaching notes) gives a reproductive phase of about 35 days and ripening of about 30 days regardless of duration. In a 110-day crop, heading and anthesis fall around days 75–85, and days 51–75 are panicle initiation to booting. The variety-days adjustment correctly stretches only the vegetative phase. The base windows need correction and KAU confirmation. **CRITICAL** for stage-specific advice and the stage-hazard verification. [Verified against general physiology; confirm with KAU] |
| Seasons | `SOW_DOY`: Virippu 1 Jun, Mundakan 1 Oct | In Palakkad, Virippu is commonly sown April–May (dry-sown before the monsoon) and **Puncha (third crop, Dec–Jan) is grown** in irrigated tracts. KAU's own Palakkad bulletin of April 2025 advises "Puncha rice (dough stage)". Puncha is missing. **HIGH.** |
| Heat at flowering | Tmax ≥ 35 °C | Supported (spikelet sterility above about 35 °C at anthesis). Daily Tmax is only a proxy for the morning anthesis window. OK with a caveat. |
| Heat ≥ 36 °C in the vegetative stage | `crop_weather_advice.csv` | Weakly justified. Vegetative rice tolerates heat better; the source says "KAU PoP" without a page. **MEDIUM.** |
| Heavy rain 64.5 mm | IMD category | OK as a weather category; the agronomic consequence depends on drainage. |
| Disease weather rules | `nwp_advisory.DISEASE_RULES` | Reasonable triggers sourced to KAU bulletins, PAU and CTCRI. **Never validated** against disease incidence. Present them as "scout" prompts, as the UI already does. |
| Pesticide advice | Practices CSVs | Good: no chemical doses; "spray only on Krishi Bhavan advice". Keep this rule. |
| Fertiliser | `rice_practices.csv` (KAU PoP 90:45:45; basal P; N and K split at tillering and PI) | Consistent with KAU PoP as cited. **The Farm-planner texts I wrote on 2026-11-03 have no page-level source** (stage jobs; "urea and potash in 2–3 doses up to panicle"; "spray in the afternoon"). They must be checked against the KAU PoP text before farmers see them. **HIGH.** |
| Other crops | `crop_practices.csv`, `crop_weather_advice.csv` | Many rows cite "General agronomic guidance; confirm with your Krishi Bhavan". That is honest but not evidence. KAU PoP has sections for coconut, banana, tapioca and vegetables; cite them. **MEDIUM.** |
| Water balance | FAO-56 Kc × ET₀, 80% effective rain | Standard. For flooded rice the farmer's real question is the standing-water level; there is no observed water level and no past rain. |
| Malayalam advice | `advice_ml`, `i18n.js` | Machine-assisted, **not reviewed by a native agronomist**. **HIGH** for a farmer product. |

## 9. Missing farmer features (prioritised)

Classification: E = essential, H = highly recommended, O = optional, N = not necessary, V = needs scientific validation
first.

| Feature | Exists? | Class | Note |
|---|---|---|---|
| Correct stage calendar (Virippu / Mundakan / Puncha, variety, farmer-entered stage) | Partial (wrong flowering) | **E** | Needs KAU source |
| Wind forecast and wind-aware spray and drying windows | No | **E** | Raw Open-Meteo wind gusts are available; label them uncorrected |
| Observed recent rain (past 3–5 days) for "irrigate today?" | No | **E** | Ogimet station, plus farmer rain reports |
| Push alerts (SMS / WhatsApp) for stage hazards | No (share button only) | **H** | Needs a provider account; the decision is yours |
| "If you ignore this" and "alternative action" lines | No | **H** | Write with KAU |
| Lodging risk (wind + rain near maturity) | No | **H / V** | Threshold needs validation |
| Waterlogging / drain-now alert | Partial (heavy-rain rule) | **H** | |
| Nursery and transplanting phases | No | **H** | |
| Native-reviewed Malayalam | Machine-assisted | **E** | Reviewer needed |
| Leaf classifier validated on Kerala photos | No | **V** | Collect about 300 labelled field photos |
| Forecast confidence explained in words | Partial | **H** | |
| Farm diary and costs | Yes (new, local only) | **H** | Keep |
| Crop-loss record (PMFBY 72 h) | Yes (record only; not filed with an insurer) | **H** | Keep; the wording is honest |
| Market prices | Removed (needs a data.gov.in key) | **O** | Only with a real source |
| Expert contact / escalation | Helpline numbers only | **H** | Krishi Bhavan contact per block |
| Yield prediction, soil-moisture sensors, chat with images by LLM | No | **N** for now | Do not add |

**Roadmap.**
- Must have:
  - stage calendar fix;
  - rain-day window fix;
  - served = verified deployment;
  - wind-aware windows;
  - advisor that uses the app's own forecasts and refuses honestly;
  - Malayalam review;
  - past-rain input.
- Should have:
  - push alerts;
  - lodging and waterlogging alerts;
  - nursery phase;
  - expert escalation.
- Could have:
  - prices;
  - community moderation.
- Not recommended:
  - yield or "AI diagnosis" claims without validation data;
  - generated pesticide doses.

## 10. AI advisor authenticity and functionality [Verified]

**It is not an AI model.** `backend/ai_agent.py` has no LLM, no embeddings and no model call. The only `generate()`
in the backend is the BLIP image captioner in `crop_classifier.py`. The advisor does three things:
- classifies intent by substring and regex (`classify_intent`, line 640);
- retrieves practice cards by keyword overlap (`practice_matches`);
- fills templates with live forecast numbers.

It has real strengths. Each request is isolated (fresh agents per call; a 12-thread test passes). It uses the
farmer's crop and location. Its practice cards are KAU-sourced. It refuses out-of-scope questions instead of
inventing answers.

**34-question test** (rice, Palakkad, unless stated):

| Outcome | Count | Examples |
|---|---|---|
| Useful and correct | 12 | Irrigate this week (water balance), brown spot, harvest timing, drain the field, fertiliser schedule, Sigatoka, banana propping, brinjal borer, coconut watering; honest "no answer" for prices and cricket |
| **Wrong question answered** | 10 | "Can I spray tomorrow?" gives "Crop Health Assessment: Healthy". "Dry paddy tomorrow?" gives an irrigation water balance. "Yellow leaves, cause?" gives "Healthy". "Rain after urea?" gives the generic fertiliser schedule. "Tomato flowers dropping" gives a leaf-curl card. "Coconut yellowing and nut fall" gives "Healthy". |
| Refused though the app has the answer | 10 | ">50 mm tomorrow?", "36 °C at flowering dangerous?", "field flooded", "heavy rain at flowering", "is it raining now?", "is the forecast reliable here?", "I am a coconut farmer, can this help?" |
| Malayalam questions | 0 of 2 understood | Both got the English "I don't have a reliable answer" |

Answering a spraying question with "Healthy" is worse than refusing, because a farmer may read it as "go ahead".
Together with the UI text "Type or speak in your language", which leads to Malayalam speech that is never
understood, this makes the advisor **CRITICAL**.

**Proposed architecture** [Recommendation]. Keep the current engine as the offline fallback.
1. An LLM (any provider; for example Claude via the Anthropic API) used only as a router and writer. It is given
   **tools** that wrap the existing, verified functions:
   - `forecast(location, crop, stage)`;
   - `work_windows`;
   - `hazards`;
   - `disease_risk`;
   - `water_balance`;
   - `practices(crop, stage)`;
   - `station_recent_rain`.
2. Retrieval over the **KAU Package of Practices** text and the KAU bulletins (chunked, with page references).
   Every agronomic sentence must cite a retrieved chunk; otherwise the answer says "ask your Krishi Bhavan".
3. Hard rules in code, not in the prompt:
   - no chemical dose unless quoted verbatim from a retrieved KAU chunk;
   - every weather number comes from a tool call;
   - probabilities are shown in words and numbers.
4. Malayalam in and out: the LLM handles it, the browser provides ml-IN speech, and answers are checked by a native
   reviewer during evaluation.
5. Escalation: a low-confidence or damage question returns the block Krishi Bhavan contact and the crop-loss record
   button.
6. Evaluation before release: 100 farmer questions with KAU-expert gold answers. Score correctness, grounding
   (citation supports claim), harmful-advice rate (target 0) and refusal appropriateness. Compare the LLM against the
   current rule engine.

This needs an API key and a budget decision, so it is yours to approve.

## 11. UX and localisation audit [Verified]

- **Translation coverage.** English and Malayalam have 252 UI keys each. **Tamil and Hindi have 66**, and advice
  text is English for both. The README says the interface is "available in English, Malayalam, Tamil and Hindi";
  qualify that.
- **Malayalam quality.** Not native-reviewed.
- **Speech.** Text-to-speech and speech input depend on the phone having an ml-IN voice. The app says so when it is
  missing, which is good.
- **Offline.** The service worker caches the app shell cache-first, including `index.html`. After an update, users
  can be stuck on an old version until the cache name changes; use network-first for navigations. The last forecast
  is kept in localStorage. `syncData()` is an empty stub, and the push handler has no backend, so both are dead code.
- **Mobile.** Layouts were built for phone width; not tested on real devices in this audit. [Assumption]

## 12. Software architecture and implementation issues

| Issue | Evidence | Severity |
|---|---|---|
| 56 uncommitted files, including model pickles | `git status` | **HIGH**: one bad command loses weeks of work; results are not reproducible from a commit |
| Code ahead of results: EMOS, Ogimet, CIs and the served-model fix are not reflected in `metrics.json` or deployed models | file dates | HIGH until the re-run |
| Demo user `demo@example.com / demo123` auto-created when MongoDB is absent | `backend/auth.py` lines 34–49 | MEDIUM (remove for deployment) |
| Without `JWT_SECRET`, tokens are invalidated on every restart; in-memory users are lost on restart | `auth.py` line 21 | MEDIUM (set `JWT_SECRET`, use MongoDB) |
| Community rain and crop reports are unauthenticated, with no rate limit | `farmer_tools.py` | MEDIUM (spam would distort "nearby reports") |
| Leaf classifier: public ViT (`wambugu71/crop_leaf_diseases_vit`), 3 rice classes, plus a hand-thresholded colour heuristic | `crop_classifier.py` lines 24, 186–195 | HIGH as a farmer claim, until validated |
| Hourly panel is raw model output | labelled in UI | OK |

## 13. Research novelty

**Not novel by itself:**
- ML post-processing of NWP (QRNN, transformers, LightGBM);
- multi-model blending;
- crop-stage advisories as such.

**Defensible and specific contributions:**
1. **Truth-source sensitivity for tropical rain post-processing.** ERA5-trained models look best against ERA5 but
   lose at the gauge; IMD-trained models win at the gauge. This has a practical consequence for model selection.
   Caveat: IMD gridding includes the gauge.
2. **Head-to-head against the operational IMD district forecast** that agromet advisories actually use, scored at
   IMD stations on matched 08:30–08:30 windows. This is rare in the literature and directly relevant to the IMD/KAU
   advisory service. Its value holds whichever way the result goes.
3. **Point-scale calibration**: grid-trained intervals under-cover at stations (69–73%), and a
   leave-one-station-out recalibration tests whether that can be corrected at farms without stations.
4. A prospective, logged verification over a full northeast monsoon.

The broad title you proposed ("framework for smallholder agriculture in data-sparse tropical regions") is **not
defensible**: the study covers one district, three stations and 32 months, with no decision outcomes. Narrow it (see
§18).

## 14. Journal publishability assessment

| Level | What is needed | Status |
|---|---|---|
| Not ready now | — | **Current state** |
| Regional / national journal (e.g. Journal of Agrometeorology, MAUSAM) after revision | Re-run with 3 stations and EMOS; fix the rain-day window; fix the stage calendar; CIs; Holm correction; honest event counts | about 2–3 weeks of work |
| Good applied journal (e.g. Meteorological Applications, Theoretical and Applied Climatology) | All of the above, plus: the official-forecast comparison on matched windows; rolling-origin operational test; PIT and sharpness; per-season and per-station results; ablations; one prospective season (to about Jan–Feb 2027); code and data DOI | about 3 months |
| Top journal (e.g. Weather and Forecasting, QJRMS, Agricultural and Forest Meteorology) | The above plus: more stations (KAU and IMD AWS), a longer archive or reforecasts, a true-ensemble baseline (ECMWF ENS), and decision-value evidence from farmers | Not realistic within an MTech timeline |

Journal names are suggestions by topical fit. Check each journal's current scope, indexing (Scopus/JCR quartile),
fees and data policy before choosing; I did not verify these today.

## 15. Major research gaps

1. Observation-based verification is thin: 1 station in the current results; 3 stations ready but not run.
2. The standard benchmark (EMOS) is absent from the results.
3. Rain-day windows are mismatched between forecasts and gauge / IMD / bulletin data.
4. Rare events: about 6 heavy-rain station days. Extremes must be verified against IMD gridded rain (702 event-cases),
   with CIs.
5. Point-scale under-dispersion.
6. Stage-specific verification uses a wrong calendar.
7. No decision-value evidence beyond idealised cost–loss curves.
8. No farmer usability data.

## 16. Recommended experiments

1. Re-run the full evaluation: 14 locations, 3 stations (ISD + Ogimet), EMOS, BSS CIs, per-station tables, and the
   2026 hold-out against stations.
2. **Matched windows.** Add an 03 UTC–03 UTC (08:30–08:30 IST) daily rain aggregation of the hourly NWP forecasts
   (`fetch._daily_from_hourly`). Train and verify rain against gauge and IMD on that window. Use the same window in
   the bulletin comparison.
3. Official forecast against ours against raw, by lead day, at Palakkad and Thrissur, for continuous values and rain
   categories (≥ 2.5, 35.5, 64.5 mm). Report hit rate, false alarm ratio, Peirce skill and CSI, with block-bootstrap
   CIs.
4. Rolling-origin operational test: retrain monthly, forecast the next month, compared with blocked CV.
5. Calibration: PIT histograms, interval width, coverage by lead and season, and leave-one-station-out recalibration.
6. Ablations: one NWP model at a time; no climatology feature; no static features.
7. Sensitivity of significance to bootstrap block length (7 / 14 / 30 days), with Holm correction.
8. **Decision-value simulation** on station truth, with farmer-elicited costs (§17, item 9). Decisions: spray (loss
   if ≥ 5 mm in the 24 h after spraying), field drying of harvested paddy (loss if rain ≥ 2.5 mm), fertiliser
   top-dressing (loss if ≥ 35 mm in 48 h). Policies: never act, always act, raw, official bulletin, ours. Report
   expected expense and regret. This is a simulation, not proof of farm benefit; label it so.
9. Prospective verification: the scheduled log started 2026-11-03. Report it after the northeast monsoon.

## 17. Prioritised development roadmap

| # | Change | Severity |
|---|---|---|
| 1 | Commit the current work (and tag the result set it belongs to) | HIGH |
| 2 | Fix the rice stage calendar, with KAU sources; add Puncha; let the farmer override the stage | CRITICAL |
| 3 | Advisor: route spraying, drying, fertiliser and rain questions to the existing work windows and hazards; stop "Healthy" answers to non-health questions; say "I can't read Malayalam yet" honestly, or add a Malayalam lexicon; change the "speak in your language" text until it is true | CRITICAL |
| 4 | Matched 08:30–08:30 rain window (research) | CRITICAL for the official comparison claim |
| 5 | Re-run the full evaluation (deploys served = verified hazards) | HIGH |
| 6 | Wind-aware spray and drying windows (raw gusts, labelled) | HIGH |
| 7 | KAU-source check of all farmer texts; native Malayalam review | HIGH |
| 8 | Recent observed rain for "irrigate today" | HIGH |
| 9 | Usability study (§ Appendix A) | HIGH (for the paper) |
| 10 | Remove the demo user, set `JWT_SECRET`, rate-limit reports, fix service-worker navigation caching | MEDIUM |
| 11 | LLM advisor with tools and RAG (§10), after approval and with an evaluation set | MEDIUM–HIGH |
| 12 | Push or SMS alerts (provider decision) | MEDIUM |

## 18. Proposed title and objectives

**Title.** *Which truth, which window, which benchmark? Verifying machine-learning post-processing of multi-model
forecasts against rain gauges and the official agromet forecast in Palakkad, Kerala.*

**Objectives.**
- O1: quantify the skill of post-processed GFS/ECMWF/ICON forecasts against IMD stations, relative to raw models,
  EMOS and the IMD district forecast.
- O2: measure how the choice of training truth (ERA5 against IMD gauge-gridded) changes rain skill at gauges.
- O3: test whether grid-trained uncertainty holds at points, and whether a station-transferable recalibration fixes
  it.
- O4: estimate the decision value for three rice field operations by simulation on station truth.

**Hypotheses.** Each is tested with the DM test and block-bootstrap CIs, with Holm correction.
- H1: post-processed CRPS is lower than EMOS at the stations.
- H2: post-processed median MAE is lower than the IMD bulletin at leads 1–5.
- H3: IMD-trained rain beats ERA5-trained rain at gauges outside the training cell.
- H4: point recalibration raises 90% coverage to between 0.85 and 0.95 without a loss in CRPS.
- H5: the expected expense of the ours-based policy is lower than the official-forecast policy for at least one
  operation.

**Figures and tables.**
- Map of sites and stations.
- Decoder agreement table.
- Main CRPS / MAE table per station.
- Lead-time curves against the bulletin.
- Rain-truth matrix.
- PIT and coverage before and after recalibration.
- Reliability diagrams with event counts.
- Decision-value curves.
- Prospective verification table.

**Limitations to state.**
- 32 months; three stations; IMD gridding includes the gauges.
- The bulletin forecast is a district value compared with point gauges.
- No measured farm outcomes.

---

## Appendix A — Farmer usability study (proposed; no data collected)

**Participants.**
- 20–30 farmers recruited through two Krishi Bhavans: one in the Palakkad Gap (e.g. Chittur), one in the west (e.g.
  Pattambi).
- Quota: at least 12 paddy growers; at least 4 each of coconut, banana and vegetable growers; at least 5 aged over
  55; at least 5 with little smartphone experience; at least 10 Malayalam-only.

**Ethics.** Approval from your institute's ethics committee, informed consent in Malayalam, no personal data stored
beyond an anonymous code. Small honorarium per local practice.

**Procedure** (about 40 minutes, in Malayalam, on the participant's own phone where possible):
1. Background questionnaire: age, land size, crops, phone use, current weather sources (IMD SMS, TV, KAU bulletin,
   WhatsApp groups).
2. Six tasks, each timed, success scored 0/1/2:
   - T1: find whether it will rain at your field tomorrow;
   - T2: decide if tomorrow suits spraying, and say why;
   - T3: say what the app advises for your crop this week;
   - T4: interpret "rain chance 70%" (correct if the answer means "likely but not certain");
   - T5: record a crop-loss event;
   - T6: ask the advisor one real question of your own (record the question and the answer verbatim).
3. SUS, the 10-item System Usability Scale, in a validated Malayalam translation or translated and back-translated.
4. Trust and usefulness: five-point scales for "I would change a farm decision based on this", "I trust the rain
   forecast", "I would recommend it to a neighbour"; plus three open questions (most useful, most confusing, what is
   missing).
5. Two-week follow-up call: did you open it, did it change a decision, what happened?

**Metrics.**
- task completion rate;
- time to the correct action;
- probability-interpretation accuracy;
- SUS (68 = average);
- trust and usefulness medians;
- advisor answer quality, rated by a KAU expert blind to the source.

**Analysis.** Descriptive statistics with 95% CIs, comparison by age and phone experience, and thematic coding of
open answers. Report negative findings.

## Appendix B — Ordered implementation plan (awaiting approval)

1. **Commit and tag.** `git add` the code; decide whether to track model binaries (Git LFS) or regenerate them.
   Verify with a clean clone, then `python -m research.metrics` and `backend/test_api.py`.
2. **Stage calendar.**
   - Files: `data/palakkad_rice_stage_calendar.csv`, `backend/nwp_advisory._stage`, `research/evaluate.rice_stage`,
     `frontend/FarmPlanner.jsx`, `i18n.js`.
   - Data: KAU PoP stage durations for short, medium and long varieties; Puncha sowing window.
   - Tests: `check_logic` cases for each season and duration.
   - Outcome: stage-hazard warnings on the right weeks. Research: the stage-hazard table becomes meaningful.
3. **Advisor routing fix.**
   - Files: `backend/ai_agent.py` (intents: spray, dry, fertilise-weather, flood, heat at stage, forecast
     reliability), `test_api.py` (the 34 questions above as regression tests), `i18n.js` (`tool_advisorNote`).
   - Outcome: no wrong-question answers; honest about language.
4. **Matched rain window.**
   - Files: `research/fetch._daily_from_hourly` (add `precip_0830`), `dataset.py`, `evaluate.py`, `rain_truth.py`,
     `paper_tables.py`.
   - Requires re-fetching hourly forecasts (the previous-runs API returns hourly; about 2–3 h for 14 locations).
   - Test: synthetic hourly series with a known 03–03 UTC sum.
5. **Full re-run.** `python -m research.update --full` (about 3–4 h). Then regenerate README / report numbers from
   `paper_tables.md`.
6. **Wind-aware windows.**
   - Files: `nwp_advisory.hourly` / `work_windows` (gusts > 20 km/h → "check" for spraying), UI label "uncorrected
     model wind".
   - Source for the threshold: KAU / ICAR spraying guidance; confirm before use.
7. **Text review.** Export every farmer-facing English and Malayalam string to a sheet for a KAU scientist and a
   native reviewer; re-import.
8. **Security hygiene.** Remove the demo user, require `JWT_SECRET` in production, rate-limit report endpoints, use
   network-first navigation in the service worker.
9. **LLM advisor** (if approved): tools wrapping existing functions, KAU PoP retrieval, the evaluation set from §10
   item 6, and the rule engine kept as fallback.
10. **Usability study** (Appendix A), then the decision-value simulation (§16 item 8) and the paper.
