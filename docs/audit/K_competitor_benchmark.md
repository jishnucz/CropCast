# K. Competitor benchmark: what other platforms actually do, and what CropCast should (and should not) copy

Access date for every web source: **4 November 2026**. Each external claim carries a grade:

| Grade | Meaning |
|---|---|
| **V** (verified) | Official technical or API documentation, an official government release, or a peer-reviewed paper |
| **VC** (vendor claim) | A vendor's marketing page or press release without technical detail |
| **U** (unverified) | News, aggregators or third-party summaries, or not confirmed |

"Not published" means a targeted search found nothing. "Not investigated" means it was left out to keep depth on what matters (brief rule 7), with the reason given. Feature claims graded VC or U are **not** treated as established capabilities.

Field numbers in the profiles follow the brief's list:

1. Purpose and users
2. Weather sources
3. NWP models
4. Lead times
5. Resolution
6. Historical weather
7. Verification method
8. Archived and verified, results public?
9. Satellite sources
10. Vegetation indices
11. Field boundaries
12. Polygon analysis
13. Crop identification
14. Growth stage
15. Soil and water
16. Disease and pest
17. Irrigation
18. AI advisor and its grounding
19. Mobile, offline and languages
20. Data and API access
21. Pricing and licence
22. Coverage and Kerala limits

---

## 1. Platform profiles

### Weather forecasting and advisory

**IMD Meghdoot** (IMD with IITM and ICRISAT; Ministry of Earth Sciences)

| Field | Finding | Grade |
|---|---|---|
| 1 | Farmers: agromet advisories and forecasts | V [S18] |
| 4 | 5-day forecast (temperature, rain, humidity, wind), updated daily; observed district weather for the past 10 days | V [S18] |
| 5 | District level; block-level advisories for about 3,100 blocks | V [S18] |
| 16 | Crop and livestock advisories | V [S18] |
| 19 | English plus 13 regional languages (2022); one later document says 12; offline mode; push notifications | V [S18] |
| 3 | Models behind the district forecast not stated in the app sources | Not published |
| 7–8 | IMD has published verifications of district forecasts in MAUSAM (2012–14 operational forecasts; block-level studies) but not a live public dashboard | V [S20]; dashboard not found |
| 9–15, 17, 18, 20, 21 | — | Not published (free government app) |

**IMD Gramin Krishi Mausam Sewa** (agromet field units and district agromet units)

- Bulletins twice a week (Tuesday and Friday), prepared by AMFUs and DAMUs from IMD forecasts with a DSS (V [S19]).
- Some DAMUs were discontinued from 2024-02-29 (U).
- In Kerala, AMFU Thrissur issues block bulletins with a 5-day forecast and crop-wise pest advice (V [S39], 2018 samples).
- CropCast already parses 211 of these bulletins (`research/results/paper_tables.md:63-64`).

**IMD Mausam app:** not investigated. The search found nothing specific on its lead times or method; Meghdoot is IMD's farmer-facing channel.

**Skymet Weather** (Skymet Weather Services Pvt Ltd)

| Field | Finding | Grade |
|---|---|---|
| 1 | Forecasts, plus agricultural risk services (crop-insurance settlement data, yield estimation); "forecasting for every tehsil" | VC [S21] |
| 2 | Own automatic-station network; reported as 3,500 to 6,500+ AWS depending on source and year | VC/U [S21] |
| 3 | Models not found (a WRF claim is not confirmed) | Not published |
| 7–8 | — | Not published |
| 9, 13 | Remote sensing for crop identification, acreage and yield | VC [S21] |
| Kerala | Built a "Kerala Rain" app for KSDMA | U [S14 thread] |

**Meteoblue** (meteoblue AG)

| Field | Finding | Grade |
|---|---|---|
| 1 | B2B weather API and consumer app | VC |
| 2–3 | "MultiModel": raw output of all available models; "meteoblue Learning MultiModel" (mLM) combines 40+ models with machine learning and is trained on station measurements | VC [S23] |
| 4 | Up to 14 days, hourly | VC [S23] |
| 7–8 | Self-published verification studies against about 500 stations, later thousands (daily precipitation HSS 0.47 vs GFS 0.42 in 2017); monthly accuracy reports (July 2026: 78,561 temperature stations); an independent conference abstract compared 7 providers at 500 locations | VC [S22]; abstract U |
| 20–21 | Credit-based API pricing | V for the structure, prices not confirmed [S23] |
| 22 | Global; no India or Kerala verification found | — |

**Windy** (Windy.com; owner not verified)

- Map viewer of several raw models (V [S24]).
- Point Forecast API: Professional tier €990 a year; ECMWF **excluded** from the point API for licensing reasons; no past forecasts available (V [S24]).
- Verification: not published.
- No agricultural features.

**Open-Meteo** (open-source weather API; citation Zippenfenig 2023)

| Field | Finding | Grade |
|---|---|---|
| 1 | Data provider, not an advisory | V [S6] |
| 2–3 | Aggregates ECMWF, GFS, ICON and many others. "Seamless" models stitch runs; temperature downscaled to a 90 m elevation model by default | V [S6] |
| 6 | Archive (ERA5); Previous Runs API (lead-time offsets, most models from January 2024); Single Runs API (one run by initialisation time, most models from 2026-04-02) | V [S1, S4] |
| Ensembles | ECMWF IFS ENS and AIFS ENS (51 members), GEFS (31), ICON-EPS (40), Google WeatherNext 2 (64); members kept for only about 3 days | V [S5] |
| 7–8 | — | Not published |
| 20–21 | Free for non-commercial use (< 10,000 calls a day); data CC BY 4.0; paid plans for commercial use | V [S2]; price VC [S7] |

**AccuWeather:** not investigated. Nothing found that is specific to Indian agriculture or to published verification.

### Precision agriculture and satellite monitoring

**Google Agricultural Understanding Platform** (Google DeepMind and Google Research; "India-first")

| Field | Finding | Grade |
|---|---|---|
| 11–12 | ALU API: field boundaries and sizes, trees and water bodies, history from 2011 | V [S16] for API docs; feature summary U |
| 13 | AMED API: crop type, crop season, field size and three years of activity history, refreshed about fortnightly | U [S16 summaries] |
| 20 | Access by **allowlisting** only (request form, restricted key) | V [S16] |
| 22 | India and several Asian countries | VC [S16] |
| Related | Being integrated into Krishi DSS | U |
| Separate work | AI monsoon-onset forecasts (NeuralGCM blended with ECMWF AIFS) sent by SMS (m-Kisan) to about 38 million farmers in 2025 | VC [S17] |
| 7–8 | No verification statistics found for the onset forecast | Not published |

**Cropin** (Cropin Technology): Cropin Cloud data platform; "Sage" uses Gemini with climate, Earth-observation and crop models to give plot-level yield, crop-stage, stress and pest outputs (VC [S26]). Its weather providers aren't named, and neither its verification nor its prices are published.

**Fasal** (Wolkus Technology)

- On-farm IoT stations ("Fasal Kranti", 12+ sensors), a 14-day "hyperlocal" forecast, pest and disease forewarnings and irrigation alerts, for horticulture (VC/U [S27]).
- Verification, prices and Kerala deployment: not published.

**Farmonaut**

- Satellite monitoring from Sentinel, Landsat and MODIS (U), NDVI and NDWI, and the "Jeevn AI" advisory (VC [S28]).
- App subscriptions of $49.99–$999.99 (App Store, VC).
- Neither its weather source nor how its advisory works is documented.

**EOSDA Crop Monitoring** (EOS Data Analytics)

- Crop-health maps, weather analytics, zoning, soil moisture and soil data, scouting, and an API; crop classification is a separate bundle (VC [S29]).
- Pricing by hectare (Essential up to 1,000 ha; VC/U).

**OneSoil**

- Free app with automatic field boundaries from Sentinel-2 by machine learning, NDVI zones and weather (VC [S30]).
- Paid tiers priced per hectare (VC/U).
- Imagery refreshes every 3–5 days "except on cloudy days" (U).

**FAO WaPOR v3** (FAO)

- Water-productivity data: actual evapotranspiration and interception (AETI) and related layers.
- **Global 300 m** dekadal (L1); 100 m only for Africa and the Near East (L2); 20 m pilot schemes, none found in India (L3).
- Near-real-time release about 3 days after each dekad ends, a better version after 6 dekads (V [S31]).
- For Palakkad only 300 m is likely, which is too coarse for 0.1–1 ha fields.

**Copernicus (Data Space Ecosystem, Sentinel Hub APIs)**

- Free Sentinel-2 L2A and Sentinel-1.
- Sentinel Hub API free quota of 10,000 processing units a month (V/U [S32]).
- No agricultural advisory: it is infrastructure.

**NASA**

- **POWER:** agro-climatology data.
  - Meteorology from MERRA-2 and the low-latency GEOS-IT, about 2 days behind.
  - **Rain:** the documentation describes IMERG precipitation (S11), but the POWER daily API's response header named MERRA-2 (June–August 2026) and GEOS-IT (late October 2026) as the source of PRECTOTCORR at Palakkad, not IMERG (queried 4 November 2026). Here POWER rain is model output, not a satellite estimate.
- **NASA Harvest:** NASA's contribution to GEOGLAM, led by the University of Maryland (V [S35]).

**ISRO Bhuvan, MNCFC and Krishi DSS**

- MNCFC runs FASAL (field-crop production forecasts), CHAMAN (horticulture, including banana) and NADAMS (drought) with ISRO support (V [S33]).
- Krishi DSS (launched 16 August 2024; Ministry of Agriculture with the Department of Space, VEDAS, RISAT-1A): crop maps, drought and crop-weather watch (U [S25]).
- These are policy tools, not farmer advisories.

### Other platforms, assessed briefly

| Platform | Included? | Reason |
|---|---|---|
| KAU agromet advisories | **Yes**, as the official baseline | CropCast already benchmarks against the IMD district forecast printed in KAU bulletins |
| xarvio Scouting (BASF) | Brief | India app from 2019: photo-based disease and weed recognition, **Malayalam** supported, linked to AgroStar for products and experts (VC [S34], 2019) |
| Plantix | Brief | Photo-based diagnosis; user numbers are vendor claims; not investigated further |
| AgroStar, DeHaat, BharatAgri | Not investigated | Input-commerce and advisory marketplaces; no technical weather or verification documentation found |
| mKisan, Kisan Suvidha | Brief | Government SMS channels; mKisan carried the 2025 monsoon-onset SMS (VC [S17]) |
| TNAU agritech portal | Not investigated | Relevant for Coimbatore agronomy (CropCast already uses TNAU doses), not for forecasting |
| Kerala government agriculture apps | Not investigated | No technical documentation found |
| Tomorrow.io | Brief | Proprietary physics and ML models plus its own satellite constellation; government farmer partnership in the Philippines (VC [S36]); no verification found |
| GEOGLAM Crop Monitor | Brief, as a method reference | Monthly expert-consensus crop conditions, checked against EO data (V [S35]) |
| Climate FieldView, xarvio FMS, DTN, IBM EIS, Planet, Digital Earth Africa | Excluded | No Kerala smallholder relevance found (row-crop or enterprise focus, commercial imagery, or Africa-only coverage) |

---

## 2. Comparison tables

Three platforms per area, chosen because they are the closest real alternative a Palakkad farmer or agency could use, or the strongest technical reference.

### 2.1 Weather forecasting

Platforms: Meghdoot/GKMS (the official channel farmers already get), meteoblue (strongest multi-model ML reference), Skymet (main Indian private forecaster).

| Capability | CropCast | Meghdoot / GKMS | meteoblue | Skymet | Recommended improvement |
|---|---|---|---|---|---|
| Models used | GFS, ECMWF IFS 0.25, ICON via Open-Meteo, post-processed by EMOS (`backend/nwp_advisory.py:24, 147-164`) | Not published | 40+ models, ML-combined (VC) | Not published | **[new]** Archive ensemble means and spreads now (L §2); test them as EMOS predictors later |
| Lead time | Days 1–6, the verified range (`research/config.py:16`) | 5 days (V) | 14 days (VC) | Not published | **[existing]** Keep 6; don't extend beyond what verifies |
| Spatial target | 14 points, 3 of them station-verified (`config.py:29-38`); any point in the district (`nwp_advisory.py:520-525`) | District and block (V) | Point (VC) | Tehsil (VC) | **[modify]** Archive the NWP grid cells covering the district (L §2.4) |
| Rain day | IMD 08:30–08:30 (`fetch.py:107-140`) | IMD convention | Not published | Not published | **[existing]** |

### 2.2 Weather verification

Platforms: IMD (the official forecast), meteoblue (the only provider found publishing regular verification), Open-Meteo (CropCast's provider).

| Capability | CropCast | IMD | meteoblue | Open-Meteo | Recommended improvement |
|---|---|---|---|---|---|
| Station verification | 3 IMD stations, blocked CV, 2026 hold-out (`research/results/served.json`, `paper_tables.md`) | Research papers on district forecasts (V [S20]) | Thousands of stations, self-published (VC [S22]) | Not published | **[new]** Continuous as-issued verification (M, N) |
| Against the official forecast | Yes: 211 bulletins (`paper_tables.md:63-70`) | — | No | No | **[existing]** Keep, and extend to the live record |
| Live and prospective | Started 2026-11-03, about 2 days, schema gaps (Q risk 8) | Not found | Monthly reports (VC) | No | **[new]** WP1–WP5 |
| Decision verification | Spraying "go" days stayed below 5 mm on 91% of occasions, value 0.48 (`served.json` `variables.precip.decisions`) | No | No | No | **[existing]** Add to the live record |

### 2.3 Probabilistic forecasting

| Capability | CropCast | IMD | meteoblue | Open-Meteo Ensemble API | Recommended improvement |
|---|---|---|---|---|---|
| Output | Full distribution, 19 quantiles, hazard probabilities from one distribution (`research/served.py:108-121`) | Deterministic district values | Probability products (VC) | Raw members (V [S5]) | **[existing]** |
| Calibration evidence | Station PIT map; Tmax 80% coverage 0.51 → 0.76 (`served.json`) | — | Not published | None (raw) | **[existing]**; keep checking it live (N) |
| Ensemble input | 3 deterministic models | — | Not published | 51 + 31 + 40 + 64 members | **[new]** Research: ensemble spread as an EMOS predictor, after about a year of archive (O §3) |

### 2.4 Field boundaries

Platforms: Google ALU (the strongest automatic boundaries for India), OneSoil (free automatic boundaries), EOSDA (commercial field management).

| Capability | CropCast | Google ALU | OneSoil | EOSDA | Recommended improvement |
|---|---|---|---|---|---|
| How a field is defined | Farmer marks a point or polygon on satellite imagery (`frontend/src/components/FieldMap.jsx`) | Automatic, India-wide (V; allowlisted) | Automatic from Sentinel-2 (VC) | Upload or draw (VC) | **[existing]** Manual marking is enough; automatic boundaries are low value for 1–2 fields per farmer |
| Area, soil, slope, water nearby | Yes: SoilGrids, elevation, OpenStreetMap (`backend/field_site.py`) | Water bodies (U) | No | Soil data (VC) | **[existing]** |
| Privacy | Coordinates stay in the push subscription and site cache only (Q risk 11) | Not applicable | Account-based | Account-based | **[modify]** Expiry for `site_cache.json` (L §9) |

### 2.5 Satellite imagery

Platforms: Copernicus Data Space (free source), EOSDA and Farmonaut (commercial wrappers).

| Capability | CropCast | Copernicus DSE | EOSDA | Farmonaut | Recommended improvement |
|---|---|---|---|---|---|
| Imagery | Basemap only, for marking (`FieldMap.jsx:74`) | Sentinel-1 and Sentinel-2, free (V/U [S32]) | Yes (VC) | Sentinel, Landsat, MODIS (U) | **[new]** Research first: Sentinel-1 radar for monsoon rice (R4 below) |

### 2.6 Vegetation monitoring

| Capability | CropCast | OneSoil | EOSDA | Farmonaut | Recommended improvement |
|---|---|---|---|---|---|
| Indices | None | NDVI zones (VC) | Crop health maps (VC) | NDVI, NDWI (VC) | **[new]** NDVI for marked fields outside the monsoon, labelled "cloud-limited" (R5) |
| Verified link to farm outcomes | — | Not published | Not published | Not published | Don't add an index without a decision it changes |

### 2.7 Crop-stage estimation

| Capability | CropCast | Cropin Sage | Google AMED | KAU bulletins | Recommended improvement |
|---|---|---|---|---|---|
| Method | Calendar from season and sowing date, adjusted for variety duration (`nwp_advisory.py:382-400`; `data/palakkad_rice_stage_calendar.csv`) | AI plot-level stage (VC) | Crop season and type, about fortnightly (U) | Stage-wise advice text (V) | **[new]** Research: detect transplanting or flooding from Sentinel-1 to confirm the calendar (R4) |

### 2.8 Agricultural advisory

| Capability | CropCast | GKMS / KAU | Fasal | Cropin | Recommended improvement |
|---|---|---|---|---|---|
| Decision rule | Cost–loss go/check/avoid, verified as served (`backend/decisions.py`; `served.json`) | Expert text | Pest and irrigation alerts (VC) | Not published | **[existing]** |
| AI advisor | Gemini with verified data attached; safety guard (`backend/advisor_llm.py`, `advisor_guard.py`) | — | Not published | Gemini-based Sage (VC) | **[modify]** Expert evaluation of AI answers (Q §6; still open) |
| Disease rules | Weather-triggered rules (`nwp_advisory.py:361-373`) | Expert | Models (VC) | Models (VC) | **[new]** Validate the rules against KAU pest-surveillance records (R7) |

### 2.9 Historical analytics

Platforms: NASA POWER and FAO WaPOR (free agricultural climate data), meteoblue (commercial history).

| Capability | CropCast | NASA POWER | FAO WaPOR | meteoblue | Recommended improvement |
|---|---|---|---|---|---|
| Historical weather for a field | ERA5 1991–2020 normals at the nearest location (`nwp_advisory.py:604-606`); measured rain recently (`recent_rain`) | Daily since 1981, global (V [S11]) | Dekadal ET since 2018, 300 m (V [S31]) | Yes (VC) | **[existing]** Enough; label the reanalysis as reanalysis |
| History of past forecasts | Reconstruction only (Q risk 2) | No | No | Not published | **[new]** As-issued archive (L) |

### 2.10 Daily data collection

| Capability | CropCast | Fasal | Skymet | IMD | Recommended improvement |
|---|---|---|---|---|---|
| Observations | 3 SYNOP stations via ISD and Ogimet; ERA5; POWER; IMD gridded yearly (`research/fetch.py`) | On-farm sensors (VC) | Own AWS network (VC) | Full network; public AWS portal locked (U [S13]) | **[new]** Separate observation pipeline with revisions (L §4); approach KAU and KSDMA for station data (U [S14]) |
| Forecast archive | Live log, gaps and no initialisation time (Q risk 8) | Not published | Not published | Not published | **[new]** WP1 |

### 2.11 Model retraining

| Capability | CropCast | meteoblue mLM | Cropin | Open-Meteo | Recommended improvement |
|---|---|---|---|---|---|
| Retraining | Weekly refit and monthly re-evaluation, **no gate** (Q risk 1) | Station-trained learning (VC) | Not published | No post-processing | **[modify]** Champion–challenger gate and registry (O) |

### 2.12 Farmer usability

Platforms: Meghdoot (official), xarvio Scouting (Malayalam diagnosis), OneSoil (simple field app).

| Capability | CropCast | Meghdoot | xarvio Scouting | OneSoil | Recommended improvement |
|---|---|---|---|---|---|
| Languages | English, Malayalam, Tamil, Hindi (machine-assisted, awaiting review) (`frontend/src/i18n*.js`) | English + 12–13 regional (V) | Includes Malayalam (VC, 2019) | Not published | **[modify]** Native-speaker review (still open) |
| Voice and sharing | Listen, spoken questions, WhatsApp (`README.md:110, 113`) | WhatsApp and Facebook sharing (V) | — | — | **[new]** SMS or IVR through KAU, KVK or mKisan (R6) |
| Offline | Last forecast saved (`README.md:119-120`) | Offline mode (V) | — | — | **[existing]** |
| Notifications | Web Push, needs HTTPS (`backend/push.py`) | Push (V) | — | — | **[modify]** Deploy on HTTPS (P WP1 host) |

---

## 3. Gap analysis

### What other platforms do better

1. **Reach and channels.** Meghdoot and GKMS reach farmers through block bulletins, apps and SMS in 12–13 languages with offline mode [S18, S19]. CropCast has no SMS or IVR route and no institutional distributor.
2. **Observations.** Skymet and Fasal operate their own sensor networks (VC). IMD has the full network but has locked public access [S13]. CropCast verifies at only three stations.
3. **Satellite field monitoring.** OneSoil, EOSDA and Farmonaut offer NDVI time series per field (VC). CropCast has none.
4. **Ensembles.** meteoblue blends 40+ models (VC); Open-Meteo exposes 51–64-member ensembles [S5]. CropCast uses 3 deterministic models.
5. **Regular verification reporting.** meteoblue publishes monthly reports (VC). CropCast's live record is days old.

### What CropCast already does better

No competitor was found that publishes **probabilistic forecasts verified at Indian IMD stations against the official IMD district forecast, together with verification of the farm decisions exactly as shown** (`paper_tables.md:63-70`; `served.json` `decisions`).

- IMD's own verification is research papers on district forecasts [S20].
- meteoblue's is global, self-published, and not tied to the official forecast or to decisions [S22].

This is CropCast's defensible advantage. It is only worth anything if the live, as-issued record keeps it true, which is why WP1–WP5 come first.

### Critical features missing

1. An as-issued forecast archive with initialisation times, run identity and append-only storage (Q risks 2, 4, 8).
2. A promotion gate and model registry (Q risk 1).
3. Frozen, versioned paper datasets (Q risk 5).
4. An observation pipeline with revisions and source categories (Q risk 7, finding 4).
5. A farmer channel that doesn't need a smartphone: SMS or IVR.

### Not worth replicating

| Feature | Why not |
|---|---|
| On-farm IoT networks (Fasal) | Hardware cost per farm, maintenance, and no evidence they beat calibrated NWP at a 1–6 day lead |
| 14-day forecasts (meteoblue) | Beyond the 6 days CropCast verifies; would show skill nobody has measured |
| Automatic field boundaries (Google ALU, OneSoil) | Needs allowlisted access [S16]; a farmer with one or two fields marks them in seconds; adds privacy exposure |
| Raw multi-model map viewers (Windy) | Farmers need a calibrated answer, not raw model maps |
| Generative "yield prediction" (Cropin Sage, VC) | No published validation; CropCast's rule is to verify before claiming |

### What can come from existing APIs

| Capability | Source | Licence | Cost | Latency | Resolution | Grade |
|---|---|---|---|---|---|---|
| Ensemble forecasts (IFS ENS, AIFS ENS, GEFS, ICON-EPS, WeatherNext 2) | Open-Meteo Ensemble API | CC BY 4.0 (Open-Meteo); ECMWF CC BY 4.0 | Free non-commercial | Per run; members kept about 3 days | 0.25° (ICON-EPS about 13 km) | V [S5, S2, S8] |
| As-issued single runs | Open-Meteo Single Runs API | CC BY 4.0 | **Not stated**: confirm | 4–6 h after initialisation (global) | Model native | V/U [S4] |
| Satellite rain | GPM IMERG (Early 4 h, Late 14 h, Final about 3.5 months); needs a free NASA Earthdata account. NASA POWER rain is not IMERG at Palakkad (Q risk 7) | NASA open data (licence not checked) | Free | As listed | 0.1°, half-hourly | V [S12, S11] |
| Reanalysis truth | ERA5 / ERA5T (Open-Meteo archive or CDS) | CC BY 4.0 from 2025-07-02 | Free | About 5 days (ERA5T); final about 2–3 months | 0.25° | V [S9, S10] |
| Soil moisture | ERA5-Land | CC BY 4.0 (as ERA5) | Free | Not checked | 0.1° | U (not investigated in detail) |
| Sentinel-2 NDVI, Sentinel-1 radar | Copernicus Data Space / Sentinel Hub | Copernicus free and open | 10,000 PU a month free | Revisit about 5 days (S2) | 10 m | V/U [S32] |
| Field boundaries | Google ALU API | Google terms | Allowlisted | — | Field | V [S16] |

### Needs original research

1. **Ensemble-spread EMOS for Palakkad.** It needs about a year of archived ensembles, because the API keeps members for only about 3 days [S5].
2. **Sentinel-1 detection of rice transplanting and flooding** under monsoon cloud, for small fields. This would confirm or correct the stage calendar, and stage-specific hazards depend on that.
3. **Disease-rule validation** against KAU pest-surveillance records.
4. **Station-window temperature targets.** Retraining Tmax and Tmin on the SYNOP windows instead of IST calendar days (Q risk 7).

### What would make CropCast especially useful in Palakkad

1. **Season-aware decisions with a public track record.**
   - **Virippu** (sown about 1 May, through the south-west monsoon) and **Mundakan** (sown about 15 September, harvest in the north-east monsoon to winter): `nwp_advisory.py:28`, `data/palakkad_rice_stage_calendar.csv`.
   - The decisions that matter most are spraying windows during the monsoon and dry harvest windows in December–January. The live track record should be reported **by season** (N §3).
2. **Monsoon cloud.** Optical satellite products (NDVI) are unreliable from June to September, so don't promise them then. Radar is the research route.
3. **Small holdings.** At 10 m a 0.2 ha field is about 20 Sentinel-2 pixels, with mixed edge pixels. Field-level indices need an "uncertain" flag. (The holding size is an illustrative example, not a measured Palakkad value.)
4. **Malayalam voice and SMS.**
   - **Have:** Listen, spoken questions and WhatsApp.
   - **Missing:** a feature-phone route.
   - **Proposed route:** a KAU, KVK or mKisan partnership, which carried 38 million SMS in 2025 [S17].
5. **Work with the official system, not against it.** Show the KAU/IMD bulletin forecast beside CropCast's, with both track records. CropCast already parses the bulletins.

---

## 4. Prioritised product roadmap

Ranked by measurable agricultural value, then effort, then dependency. Engineering detail is in P.

| Rank | Item | Measurable value | Effort | Depends on |
|---|---|---|---|---|
| R1 | As-issued archive, observation pipeline, verification, live dashboard (WP1–WP5) | Real operational error of every forecast and decision, which nobody else publishes | L, over several packages | An always-on host |
| R2 | Promotion gate, registry, frozen datasets (WP7–WP8) | Protects the verified quality (no silent regressions) | M | R1 for live evaluation; frozen datasets can start at once |
| R3 | Archive ensemble means and spreads daily (cheap; starts the clock) | Enables the ensemble research a year later | S | WP1 |
| R4 | Sentinel-1 rice-stage confirmation (research) | Correct stage gives the correct hazard and decision timing | L | Field marking (exists); CDSE access |
| R5 | Sentinel-2 NDVI for marked fields outside the monsoon | Scouting prompt; value unproven, so test with farmers first | M | CDSE quota |
| R6 | SMS or IVR through KAU, KVK or mKisan | Reach: largest farmer value, mostly non-technical | M (partnership) | R1 track record as the argument |
| R7 | Disease-rule validation with KAU | Turns rules into verified advice | L (research) | KAU data |
| R8 | IMERG Late as "satellite rain estimate" beside gauge and farmer reports | Fills gaps between stations; must be labelled `satellite_estimate` | S–M | WP2 |

---

## Sources

All accessed 2026-11-04.

| ID | Source | URL | Grade |
|---|---|---|---|
| S1 | Open-Meteo Previous Runs API | https://open-meteo.com/en/docs/previous-runs-api | V |
| S2 | Open-Meteo terms of use | https://open-meteo.com/en/terms | V |
| S3 | Open-Meteo model updates and metadata | https://open-meteo.com/en/docs/model-updates | V |
| S4 | Open-Meteo Single Runs API | https://open-meteo.com/en/docs/single-runs-api | V |
| S5 | Open-Meteo Ensemble API | https://open-meteo.com/en/docs/ensemble-api | V |
| S6 | Open-Meteo Forecast API documentation | https://open-meteo.com/en/docs | V |
| S7 | Open-Meteo API subscriptions (blog, prices) | https://openmeteo.substack.com/p/api-subscriptions-for-commercial | VC |
| S8 | ECMWF open data; AIFS data | https://www.ecmwf.int/en/forecasts/datasets/open-data ; https://www.ecmwf.int/en/forecasts/datasets/aifs-machine-learning-data | V |
| S9 | ECMWF: release of ERA5T; ERA5 documentation | https://forum.ecmwf.int/t/release-of-era5t/1136 ; https://confluence.ecmwf.int/spaces/CKB/pages/76414402/ERA5+data+documentation | V |
| S10 | ECMWF forum: CC-BY replaces Copernicus licence (2 July 2025) | https://forum.ecmwf.int/t/cc-by-licence-to-replace-licence-to-use-copernicus-products-on-02-july-2025/13464 | V |
| S11 | NASA POWER data sources | https://power.larc.nasa.gov/docs/methodology/data/sources/ | V |
| S12 | GPM IMERG Early, Late and Final runs | https://gpm.nasa.gov/taxonomy/term/1357 ; https://gpm.nasa.gov/taxonomy/term/1415 ; https://gpm.nasa.gov/taxonomy/term/1417 | V |
| S13 | Down To Earth: IMD locking its AWS/ARG portal | https://www.downtoearth.org.in/climate-change/imd-locking-up-its-awsarg-data-portal-hampers-public-weather-alerts-experts | U |
| S14 | Onmanorama: Kerala adds 51 AWS (Aug 2026) | https://www.onmanorama.com/news/kerala/2026/08/15/kerala-adds-51-automatic-weather-stations-to-boost-real-time-disaster-monitoring.html | U |
| S15 | Ogimet home page (conditions of use) | https://www.ogimet.com/ | V (for what it states) |
| S16 | Google Agricultural Understanding API docs; DeepMind page | https://developers.google.com/agricultural-understanding/api ; https://deepmind.google/science/agricultural-understanding/ | V / VC |
| S17 | Google: AI monsoon predictions for 38 million farmers | https://blog.google/technology/research/indian-farmers-monsoon-prediction/ | VC |
| S18 | IMD press release on Meghdoot (24 Aug 2022) | https://internal.imd.gov.in/press_release/20220824_pr_1790.pdf | V |
| S19 | IMD GKMS standard operating procedure | https://mausam.imd.gov.in/imd_latest/contents/pdf/gkms_sop.pdf | V |
| S20 | MAUSAM: Verification of district level weather forecast | https://mausamjournal.imd.gov.in/index.php/MAUSAM/article/view/1410 | V |
| S21 | Skymet company presentation (GeoSmart 2023) | https://geosmartindia.net/2023/presentations/18-oct/new-space-economy/session-4/Skymet-Beyond-Weather-Arjun-m.pdf | VC |
| S22 | meteoblue verification studies; monthly accuracy reports; EMS 2023 abstract | https://content.meteoblue.com/en/research-education/weather-data-accuracy/verification-studies ; https://business.meteoblue.com/articles/forecast-transparency-meteoblue-monthly-accuracy-reports ; https://meetingorganizer.copernicus.org/EMS2023/EMS2023-382.html | VC / U |
| S23 | meteoblue Forecast API (mLM) | https://content.meteoblue.com/en/business-solutions/weather-apis/forecast-api | VC |
| S24 | Windy Point Forecast API pricing | https://api.windy.com/point-forecast/pricing | V |
| S25 | Krishi DSS launch (YourStory, Aug 2024) | https://yourstory.com/2024/08/govt-launches-satellite-based-farm-decision-support-system | U |
| S26 | Cropin Sage | https://cropin.com/cropin-sage/ | VC |
| S27 | Fasal Kranti (NITI Aayog Frontier Tech story) | https://frontiertech.niti.gov.in/story/precision-farming-innovation-fasal-krantis-transformative-impact-on-indian-agriculture/ | U |
| S28 | Farmonaut terms of service | https://farmonaut.com/home/terms-of-service | VC |
| S29 | EOSDA Crop Monitoring: account and pricing | https://eos.com/user-guide/crop-monitoring/account-and-pricing/ | VC |
| S30 | OneSoil help centre | https://help.onesoil.ai/en/articles/5237693-what-is-onesoil | VC |
| S31 | FAO WaPOR data | https://www.fao.org/in-action/remote-sensing-for-water-productivity/wapor-data/en | V |
| S32 | Copernicus Data Space: Sentinel Hub processing units | https://dataspace.copernicus.eu/node/2602 | V/U |
| S33 | PIB: FASAL and CHAMAN (MNCFC) | https://pib.gov.in/PressReleasePage.aspx?PRID=1741940 | V |
| S34 | xarvio Scouting app for India (2019) | https://www.xarvio.com/ca/en/news/scouting-app-for-farmers-in-india.html | VC |
| S35 | GEOGLAM Crop Monitor methodology | https://cropmonitor.org/methodology | V |
| S36 | Tomorrow.io agriculture | https://tomorrow.io/solutions/agriculture/ | VC |
| S37 | GitHub Docs: disabling and enabling a workflow | https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows | V |
| S38 | Hetzner cost-optimised cloud; price comparison (Aug 2026) | https://hetzner.com/cloud/cost-optimized ; https://kimmo.suominen.com/stuff/cpc-2026-08.txt | V / U (price) |
| S39 | KAU block agromet bulletin (AMFU Thrissur, 2018 sample) | https://www.kau.in/sites/default/files/aasreports/irkd_eng_45_bulletin_0.pdf | V |
