# CropCast: where it stands, what to do next (5 November 2026)

Answers to six questions:
- Which models have been run?
- Is this the right path, and how would I do it?
- Are the predictions correct?
- Why don't IMERG and ERA5 show in the app?
- Can we get more data?
- Will farmers trust and use it, and what is new about it?

Every number comes from a file in this repository, named next to it.

## Short answers

- **Path.** Yes, the path is right. Correcting global weather models statistically into calibrated chances is how weather services make local forecasts for 1–7 days. The earlier notebooks that trained LSTMs and Transformers on weather history could not do this. The pipeline was right to leave them.
- **Accuracy.** The predictions are good for temperature and useful for rain. Two things are still weak: amounts on very heavy rain days, and heat-day chances.
  - These numbers come from forecasts made by a model that had seen no 2026 data, checked against IMD stations for January–October 2026.
  - The night low was within 1 °C 73% of the time; the daytime high was within 2 °C 81% of the time.
  - The forecast beat the official IMD district forecast farmers receive, by about 1 °C on temperature and 1 mm on rain.
- **IMERG and ERA5 in the app.** They did not show for three reasons:
  - The live record only started on 3 November.
  - The app hides accuracy until there are 30 days of checks.
  - ERA5 arrives about 5 days late.

  A bug also stopped IMERG after one manual run. That is fixed: IMERG now comes in every day, the map has a satellite rain layer, and the live record says when each source arrives.
- **More data.** Yes:
  - Four more weather models, including ECMWF's AI model AIFS, were fetched and tested.
  - Added to the current three, they cut the daytime-high error at the stations by about 20% in the clean 2026 test (CRPS 0.85 → 0.69 °C), and rain improved too. This is the biggest gain found so far.
  - IMD's official block-level forecast is archived every day.
  - The single biggest gain would be IMD's automatic stations and rain gauges inside the district. That needs a registration only you can make (see "What I need from you").
- **Trust and use.** Nobody knows yet, and the evidence from India says an app or SMS alone rarely changes what farmers do. Trust comes through people farmers already rely on, and through a visible record of being right. A small pilot with Krishi Bhavan officers and padasekhara samitis is the next step that matters most.
- **Novelty.** The new contribution is a complete, verified chain:
  - from weather models to field-work decisions;
  - checked against three independent truths and against the official forecast;
  - run live under a pre-registered promotion gate;
  - with an evaluation finding that changes which models look best.

## 1. Models you have run

| Group | Models | Where | Result in one line |
|---|---|---|---|
| Raw weather models | GFS, ECMWF IFS, ICON, their mean, and the three as a small ensemble | `research/evaluate.py`, `research/results/metrics.json` | Raw forecasts are biased and far too confident (90% intervals hold 1–49% of the time) |
| Baselines | ERA5 climatology 1991–2020, station climatology (NOAA ISD before 2024) | same, `served.json` | The bar to beat |
| Statistical correction | MOS (linear regression), EMOS (Gaussian for temperature, censored logistic for rain) | same | EMOS is as good as anything at the stations and in 2026; it is served |
| Machine learning | LightGBM (quantile), QRNN (quantile neural network), Transformer | same | Best against ERA5, but not better than EMOS at the stations; worse for Tmin |
| Rain truth | Each method trained on ERA5 rain and again on IMD gauge rain | `research/rain_truth.py`, `rain_truth.json` | Every method is better at the gauges when trained on gauge rain (EMOS CRPS 4.33 → 4.13 mm; p < 0.003 for all); served rain learns from IMD gauge rain on the 08:30 window |
| Hazard models | Raw ensemble share, chances from MOS/EMOS/QRNN quantiles, logistic regression, LightGBM classifier, MOS+QRNN average | `research/experiments.py`, `experiments.json` | Per hazard the best was chosen; the app now reads every chance from the one served distribution |
| Served forecast | EMOS for every subset of the three models (it survives a missing model), plus the station PIT map per season | `research/served.py`, `served.json` | See section 3 |
| Retraining schedules | Static, quarterly, monthly, weekly, sliding-window, seasonal refits | `research/experiments_cadence.py`, `runs/cadence.json` | No schedule beat "trained to 2025" for Tmax in 2026; refits go through the gate |
| Extensions (5 Nov) | EMOS fitted on each station's own record; censored shifted gamma rain; seasonal EMOS; ensemble-spread EMOS | `research/experiments_extensions.py`, `runs/extensions.json`, `research/ensemble.py` | Station EMOS helps temperature (about 0.05 °C CRPS); gamma rain does not help; ensembles are being archived |
| More forecast models (5 Nov) | + JMA GSM, GEM (since 2024), + ECMWF AIFS, UK Met Office (since 2025) | `research/experiments_more_models.py`, `runs/more_models.json` | See section 5 |
| Live shadow models | MOS, LightGBM, QRNN, Transformer, run every morning beside the served forecast | `research/shadow.py` | Archived and verified, never shown to farmers |
| Earlier prototypes (before this pipeline, not in the repository now) | LR, RF, XGBoost, LightGBM, SVM, LSTM, BiLSTM, CNN-LSTM, attention LSTM, time-series Transformer, PatchTST, GRU, ARIMA, Seq2Seq LSTM weather forecaster, soft-voting ensemble | project notes | They predicted crop-stress labels made from the same weather data (circular), and forecast weather from weather history alone. Right to drop |

## 2. Is this the right path? How I would do it

**Yes.** For 1–7 days ahead, the skill comes from global weather models, not from past weather alone. What is left is to correct their bias, make their spread honest, and turn them into chances of the events that matter for a job in the field. That is what CropCast does. The machine-learning challengers were tested fairly, and they lost or tied at the stations. With under three years of forecasts that is the expected result, and it is a finding the paper can stand on.

How I would build it. This is mostly what exists, plus the gaps:

1. **Inputs:**
   - as many independent weather models as can be archived by lead time: GFS, ECMWF IFS, ICON, and now JMA, GEM, UKMO and ECMWF's AI model AIFS (section 5: tested, a large gain for the daytime high);
   - ensemble members for spread (archiving since 5 November);
   - IMD's own models (NCMRWF's NCUM and NEPS) if their archive can be obtained.
2. **Method.** EMOS: Gaussian for temperature, censored logistic for rain.
   - At places with a station, use parameters fitted to that station (done, as a candidate).
   - Elsewhere, use the pooled model with the station map.
   - Keep machine-learning models as shadow challengers, and revisit them when the record is longer.
3. **Truth:** as many in-district gauges as possible (section 5), IMD gridded rain for training, IMERG for daily rain checks, ERA5 only for temperature.
4. **Products:** chances of the events that change a decision, and go/wait calls per job. This already exists.
5. **Governance:** a live as-issued record, a registry and a pre-registered gate. This already exists, and it is unusual.
6. **Delivery:** Malayalam voice and WhatsApp through Krishi Bhavan officers and padasekhara samitis. This is the biggest gap.

What I would fix first:
- **Very heavy rain amounts.** On station days with at least 64.5 mm (observed mean 85 mm), the forecast median averaged 26 mm (`paper_tables.md`).
- **Heat-day chances.** They were no better than the station's own climatology: Brier skill −0.12 for 35 °C in cross-validation and −0.09 in 2026.
- **January–February daytime highs.** In 2026 they ran 1.5–1.7 °C too warm (section 3). Station EMOS targets exactly this kind of station bias.

## 3. Are the predictions correct?

**The fair test.** The model was trained only on data to the end of 2025. It forecast January–October 2026, checked against the IMD stations at Palakkad, Thrissur and Coimbatore. That is the situation the live app is in. Source: `docs/audit/analysis/holdout_by_month.json`; all six lead days pooled.

| | Typical error | Within 1 °C | Within 2 °C | 80% range held |
|---|---|---|---|---|
| Daytime high | 1.20 °C | 51% | 81% | 76% (a little narrow) |
| Night low | 0.76 °C | 73% | 96% | 82% |

- **Rain** (rain day = at least 2.5 mm; "said rain" = a chance of 50% or more):
  - 54% of rain days were caught, and 35% of the rain calls were false alarms.
  - The best months were June (80% caught) and October (74%).
  - In the dry months there were few rain days, and they were missed.
  - The 80% range held 89% of the time.
- **Month by month,** the daytime high was best from March to October (typical error 0.9–1.3 °C). It was worst in January–February, 1.6–1.9 °C, with a warm bias.
- **Against the official forecast,** the IMD district forecast in KAU bulletins, over 211 issue dates and checked at the stations (`paper_tables.md`):

  | | Official | CropCast |
  |---|---|---|
  | Typical error, daytime high | 2.40 °C | 1.40 °C |
  | Typical error, night low | 1.78 °C | 0.80 °C |
  | Typical error, rain | 7.40 mm | 6.39 mm |
  | Days with at least 35 mm rain caught | 5% | 21% at a 50% chance, 58% at a 10% chance |
- **Against station climatology,** the served forecast's CRPS skill is:

  | | Cross-validation | 2026 |
  |---|---|---|
  | Daytime high | +0.08 | +0.10 |
  | Night low | +0.18 | +0.21 |
  | Rain | +0.10 | +0.07 |

  Positive means better than "the usual weather for that day at that station" (`served.json`).
- **Live record.** Forecasts have been checked against stations since 3 November: 1 daytime high and 6 night lows so far, too few to judge. Accuracy rows appear after 30 days, from about 4 December 2026. The 5 November update ran at 11:20 because the PC was off at 07:00. A PC that sleeps through 07:00 weakens the as-issued record, so a small cloud host is worth considering.

## 4. Why IMERG and ERA5 did not show, and what changed

1. **The record is new.** Live forecasts start on 3 November, and the first verifiable day is 4 November. The app deliberately hides summaries until 30 days, so a few lucky or unlucky days cannot mislead. This was only stated in small print; the live record now says it plainly, with the date numbers will appear.
2. **ERA5 is about 5 days late.** It has data up to 30 October, before the first live forecast. The live record now says so, instead of "no station report".
3. **IMERG was not being fetched.** The daily update ran the verification without IMERG. Only a manual run with `--fetch-obs` fetched it, and that also re-downloads Ogimet. Now `research.update` calls `research.verify --fetch-imerg` every day; IMERG reaches 3 November and follows about a day behind.
4. **"IMERG images":** the district map has a new **Satellite rain** button. It overlays NASA's latest half-hourly IMERG image (through NASA GIBS, no account needed) with a mm-per-hour legend, labelled in all four languages.
5. **Two smaller issues:**
   - The rain forecasts issued on 3 and 4 November were logged without their window, so they are never matched. Ingestion refuses to guess, by design; it is fixed from the 5 November issue.
   - The monitor step crashed on shadow-model lines; that is fixed.

**How good is ERA5 as a truth?** At the three stations, on the stations' own windows, 2024–2026 (`docs/audit/analysis/reanalysis_vs_station.json`):

| Station | Daytime high: r, bias | Night low: r, bias | Daily rain: r, false-alarm share of rain days |
|---|---|---|---|
| Palakkad | 0.91, −0.2 °C | 0.79, +0.3 °C | 0.46, 0.32 |
| Thrissur | 0.85, −1.1 °C | 0.81, +0.9 °C | 0.49, 0.35 |
| Coimbatore | 0.92, −1.4 °C | 0.90, +0.6 °C | 0.28, 0.65 |

- **Temperature:** ERA5 is a reasonable truth.
- **Daily rain at a point:** ERA5 is a poor truth, which is why served rain learns from IMD gauge rain.
- **ERA5-Land** (9 km) was worse for the daytime high at all three stations, with a cold bias of 1.5–2.8 °C. It was mixed for the night low, and gave no complete rain windows, so it is not used.

## 5. More data: what I checked

| Source | What it adds | Access | Status |
|---|---|---|---|
| JMA GSM and GEM global models (archived by lead time since 2024) | Two more independent forecasts | Open-Meteo Previous Runs, free | Tested at the stations: see below |
| ECMWF AIFS (AI model, operational since Feb 2025) and UK Met Office global (since 2025) | The newest and often most skilful global models | same | Tested at the stations: see below |
| CMA GRAPES, Météo-France ARPEGE, GraphCast, KMA, BOM ACCESS | – | same | Not usable: day 5 missing, patchy, or stopped in 2026 |
| ECMWF (51) and GFS (31) ensemble members | Honest spread | Open-Meteo Ensemble API, forward only | Archived daily since 5 Nov; trains at 180 days (May 2027) |
| Past ensembles (TIGGE) | Train the ensemble model now, not in May 2027 | Free ECMWF account | Needs your account |
| IMD block-level forecast (IMD Thiruvananthapuram) | The official forecast at the same scale as ours: 12 of our 14 locations | Public PDF, replaced daily, not archived by IMD | Archived daily since the 4 Nov issue (`research/data/imd_block_forecasts.csv`). Its temperature, humidity and wind are the same for all Palakkad blocks; only rain varies |
| IMD automatic stations and rain gauges in the district (Ottapalam AWS, Mannarkkad AWS, Mangalam Dam AWS, Ottappalam gauge, and more) | Gauges at several of the 11 locations that have none | IMD Data Supply Portal (dsp.imdpune.gov.in): registration and a data request; academic requests are usually free | Needs your registration; the most valuable item here |
| IMD gridded rain for 2026 | Rain truth for 2026 at every location | Free | Published about a year after the year ends (early 2027) |
| IMERG Late | Satellite rain at every location | NASA Earthdata (token in .env) | Daily from now |
| ERA5-Land | Finer reanalysis | Free | Checked: worse than ERA5 at the stations; not used |
| KAU agromet observatories (Pattambi RARS is in the district) | An in-district station with decades of records | Request to KAU | Best asked through your guide |
| Kerala dam and irrigation gauges (Malampuzha, Mangalam, Pothundy, Kanjirapuzha, Walayar, Meenkara, Chulliyar) | Gauges near 6 or more locations | Irrigation Department / India-WRIS | Not checked in detail; may need a request |

**More forecast models, tested.** Source: `research/results/runs/more_models.json`.
- Method: station-specific EMOS at the three IMD stations.
- Each row compares against the same EMOS with only GFS, ECMWF and ICON, on identical rows.
- P-values are Holm-adjusted over 18 comparisons. CRPS changes: negative is better.

| Added to GFS, ECMWF, ICON | Daytime high, cross-validated | Daytime high, 2026 | Night low, 2026 | Rain, 2026 |
|---|---|---|---|---|
| JMA + GEM (from 2024) | −0.052 °C (p < 0.001) | −0.067 °C (p < 0.001) | −0.002 °C (n.s.) | −0.12 mm (p 0.17) |
| AIFS (from 2025) | −0.112 °C (p < 0.001) | −0.122 °C (p < 0.001) | +0.038 °C, worse (p 0.11) | −0.34 mm (p 0.006) |
| All four (from 2025) | −0.164 °C (p < 0.001) | −0.167 °C (p < 0.001): 0.85 → 0.69, about 20% lower | +0.029 °C (n.s.) | −0.25 mm (p 0.19) |

In cross-validation:
- Rain improves by 0.19 mm with JMA + GEM (p 0.006), 0.12 mm with AIFS (n.s.) and 0.34 mm with all four (p 0.19).
- The night low improves by 0.006–0.023 °C.

Reading:
- **The daytime high improves a lot, and in both tests.** AIFS is the biggest single contributor.
  - Its raw forecast has one of the largest errors, 2.2 °C, because its 6-hourly output misses the afternoon peak.
  - Its day-to-day signal is the best of all seven models at every lead: correlation of anomalies 0.79 at day 1, against ECMWF's 0.71.
  - So once its bias is corrected, it adds the most.
- **The leakage check passed** (`docs/audit/analysis/aifs_lead_check.json`):
  - AIFS's skill falls with lead time like a real forecast's;
  - its gain shrinks from −0.13 °C at day 1 to −0.08 °C at day 6;
  - its day-1 and day-2 forecasts of the same day differ.
- **Rain improves in every combination,** though only some gains survive the correction. **The night low does not improve.**
- **Caveats:**
  - AIFS and UKMO exist only from 2025, so their models trained on about one year.
  - There are only three stations.
  - Only station-specific EMOS was tested. The pooled model for the other 11 locations needs the four models fetched there too, about 2 hours of downloads.
- **What it means:** this is the largest single improvement found in the project, and a new result: an AI weather model as an input to station post-processing in South India. Next steps:
  1. fetch the four models at all 14 locations;
  2. add them to the served EMOS, with a fallback when one is missing;
  3. register the result as a candidate for the gate.

## 6. Will farmers trust it and use it?

**What the evidence says:**
- In government-commissioned surveys of farmers who receive IMD's agromet advisories, most rate them reliable. Awareness, however, has been low: one study found only about a quarter of farmers aware of the service.
- A randomized trial in Haryana found that SMS weather advice did not significantly change what farmers did. The authors suggest that farmers are not used to acting on weather advice.
- In Andhra Pradesh, satisfaction was high, but credibility limited sustained use, and advice spread best from farmer to farmer.

The message is that an app alone will not be enough. Trust is built slowly, through people farmers already rely on, and through being visibly right.

**What CropCast already does well:**
- It is local, to the block.
- It tells farmers what to do (spray, dry, top-dress: go or wait), not just "60% rain".
- It shows its own record ("yesterday: forecast vs measured").
- It speaks Malayalam, Tamil, Hindi and English.
- It beats the official forecast on the same days.

**What it lacks:**
- It has never been tested with farmers.
- There is no delivery through the channels they use (WhatsApp, voice, SMS, Krishi Bhavan officers).
- Chances are not yet phrased simply ("7 in 10").
- Weak spots could cost trust on exactly the days that matter: it under-calls very heavy rain amounts, and its heat-day chances are not better than climatology.

**What to do:**
- Run the pilot already designed in `docs/field_study/`: 20–30 farmers and 5–10 officers across the taluks, over one season, measuring use, decisions and outcomes.
- Add a daily Malayalam WhatsApp message through a Krishi Bhavan officer or a padasekhara samiti. A samiti decides field operations for a whole paddy tract, so one trusted message reaches many farms.
- Show "yesterday's forecast and what happened" in that message.

**Would farmers use it?**
- Some would: younger farmers with smartphones, and the samitis that coordinate spraying and harvest.
- Most would only through a person they trust.
- The honest answer is that the pilot will tell.

## 7. What is new (novelty), and how to say it

What the paper and the system can claim:

1. **A complete, verified chain** from global weather models to field-work decisions for smallholder rice in Kerala. It is checked against IMD stations, IMD gauge-gridded rain and ERA5, and against the official forecast farmers actually receive, with paired significance tests. Most advisory studies stop at skill against a reanalysis, or never compare with the official advisory.
2. **The truth changes the winner.** Against ERA5, the neural models look best. At the stations and in the clean 2026 test, simple EMOS is as good or better. This is a methodological warning for machine-learning weather studies in regions with few gauges.
3. **Decisions are verified.** The app's own go/wait rules were scored at the stations, with relative economic value against the official and raw forecasts.
4. **It runs operationally under governance** that post-processing studies rarely have: a live as-issued archive, three independent references, a model registry and a promotion gate written before any candidate was trained.
5. **It is reproducible.** The frozen data and hashes reproduce every paper number with one command.
6. **An AI weather model as an input to station post-processing.** Adding ECMWF's AIFS to station EMOS cut the daytime-high CRPS by 0.12 °C in the clean 2026 test, and by 0.17 °C (about 20%) with JMA, GEM and UKMO as well (section 5). This is the first station-level test of this kind in South India that I could find; published AIFS post-processing work so far is on gridded wind. It would make a strong second paper.

**What not to claim:**
- "first ever" anything without a search to back it;
- that deep learning beats statistics (here it does not);
- any measured benefit on farms (not measured yet; the decision value is a simulation).

## What I need from you

1. **IMD Data Supply Portal** (dsp.imdpune.gov.in): register as a student and request daily rainfall, Tmax and Tmin for all AWS, ARG and rain-gauge stations in Palakkad district, March 2024 to now. Ask your guide for a letter if they want one. This is the largest data gain available.
2. **ECMWF account** (free) for TIGGE, if you want the ensemble model trained now rather than in May 2027.
3. **KAU:** through your guide, ask for the Pattambi (RARS) and Vellanikkara daily weather records.
4. **The pilot:** two or three Krishi Bhavan officers or padasekhara samitis willing to try a daily Malayalam message for one season.
5. **Keep the PC on at 07:00,** or let me move the daily job to a small cloud host, so the live record stays as issued.

Sources for section 6 and the AIFS note:
- MoES / PIB releases on NCAER impact studies of agromet services: <https://www.moes.gov.in/sites/default/files/PIB1913976.pdf>, <https://moes.gov.in/sites/default/files/LS_US_87_02032016.pdf>
- Haryana SMS trial (Climate Risk Management, 2021): <https://www.research-collection.ethz.ch/items/0a52a094-2931-4e8f-9ce7-3deda2fda56e>
- Andhra Pradesh AAS adoption (Frontiers in Sustainable Food Systems, 2023): <https://www.frontiersin.org/journals/sustainable-food-systems/articles/10.3389/fsufs.2023.1284880/text>
- ECMWF on AIFS in operations and its 2025 performance: <https://www.ecmwf.int/en/newsletter/187/news/forecast-performance-2025>
- Post-processing IFS and AIFS ensembles (wind; arXiv 2606.02508): <https://arxiv.org/html/2606.02508>
