# Q. Current-state audit: what exists, what is at risk, and which scientific rules the code breaks

Audit date: 4 November 2026. Working tree audited as it stands, including uncommitted changes (`git status` shows most research and backend files modified or untracked; nothing here is pinned to a commit).

Everything in this document is read from the repository. External facts are cited to sources listed in [K_competitor_benchmark.md](K_competitor_benchmark.md#sources) (S-numbers), with grades V (verified), VC (vendor claim) and U (unverified).

## Contents

1. [How the audit was done](#1-how-the-audit-was-done)
2. [What already exists: claim-by-claim verification](#2-what-already-exists-claim-by-claim-verification)
3. [Where the README and the code disagree](#3-where-the-readme-and-the-code-disagree)
4. [Risks 1–11: confirmed or dismissed](#4-risks-111-confirmed-or-dismissed)
5. [Scientific rules: compliance table](#5-scientific-rules-compliance-table)
6. [Other findings](#6-other-findings)

---

## 1. How the audit was done

**Read-only commands run:**

| Command | What it showed |
|---|---|
| `git status --short`, `git log --oneline` | The working tree is mostly uncommitted (last commit `0089022`). |
| `schtasks /query`, `Get-ScheduledTask` (query only) | The scheduled task's state (§4, risk 3). |
| `python -B -m research.metrics` | `metrics self-check ok`. Writes nothing (`research/metrics.py:90-104`). |
| `python -B docs/audit/analysis/live_log_profile.py` | Profile of `backend/live_log.jsonl`, written to `docs/audit/analysis/live_log_profile.json`. |
| `python -B docs/audit/analysis/power_analysis.py` | Days needed to separate models, written to `docs/audit/analysis/power_analysis.json`. Uses the saved out-of-fold forecasts; refits nothing. |

`-B` stops Python writing bytecode into the repository.

**Not run:**

- **`backend/test_api.py`.** It writes into production files:
  - it calls `nwp_advisory.forecast()` (`test_api.py:223, 233, 242`), which appends "app" lines to `backend/live_log.jsonl`;
  - it deletes and rewrites `backend/push_subs.json` (`test_api.py:309-311`).
- **No data API was called from code.** That includes `research.monitor`, which calls the ERA5 archive.

---

## 2. What already exists: claim-by-claim verification

Verdicts: ✅ confirmed · ◐ partly · ✗ refuted.

### Data and truth

| README claim | Verdict | Evidence | Note |
|---|---|---|---|
| Lead-time forecasts from the Open-Meteo Previous Runs API (`gfs_seamless`, `ecmwf_ifs025`, `icon_seamless`) | ✅ | `research/fetch.py:17, 82-104`; `research/config.py:15` | Hourly `temperature_2m_previous_dayN` and `precipitation_previous_dayN`, aggregated to IST days (`fetch.py:72-79, 94-96`). Fetched about 7 days after the valid date (`fetch.py:272`), never on the issue day. |
| 81,214 pairs, 14 locations, 968 days, 2024-03-01 to 2026-10-28, leads 1–6 | ✅ | Recomputed from `research/data/pairs.csv.gz` | Sreekrishnapuram is dropped as a grid-cell duplicate (`research/dataset.py:281-292`). |
| Station truth: IMD 43335, 43357, 43321; NOAA ISD to 2025-08-24, then Ogimet SYNOP; 98–100% agreement | ✅ | `config.py:29-31`; `fetch.py:186-200, 224-253`; `dataset.py:58-92, 164-179, 210-216`; `research/results/station_sources.json` | Measured agreement is 99.1–100% (n = 215–236 days per station and variable). |
| IMD 0.25° gauge-gridded rain, published about a year later | ✅ | `fetch.py:256-268`; `dataset.py:34-47`; `backend/nwp_models/meta.json` | The rain target ends 2025-12-30. |
| ERA5 via the Open-Meteo archive; NASA POWER as an independent check | ✅ | `fetch.py:154-183` | ERA5 daily values are IST calendar days (`timezone=TZ`). POWER is not independent observation: the POWER daily API's response header named MERRA-2 (June–August 2026) and GEOS-IT (late October 2026) as the source of PRECTOTCORR at Palakkad, not IMERG (queried 4 November 2026), so it is model output (risk 7). |
| Meteostat checked and rejected | ◐ | `README.md:152-153` only | The check is not in the code: no Meteostat fetch or analysis exists. The claim is documentation only and can't be reproduced. |
| Rain on the IMD 08:30–08:30 day (`fetch_rain0830`, `RAIN_WINDOW`) | ◐ | `fetch.py:107-140`; `config.py:23-25`; `nwp_advisory.py:156-163, 535-537` | True for the served model, rain_truth and the paper's official and decision analyses. **Not** true for the CV method comparison at stations in `metrics.json` and paper Table 1 (risk 7). |
| 211 KAU bulletins (`fetch_bulletins`) | ✅ | `research/fetch_bulletins.py`; `research/results/paper_tables.md:63-70` | 211 bulletins and 1,715 matched forecast days, 2024-09-01 to 2026-10-28. |

### Models and serving

| README claim | Verdict | Evidence | Note |
|---|---|---|---|
| EMOS served for Tmax, Tmin and rain, with a two-model fallback | ✅ | `research/served.py:4-7, 87-104, 375-398`; `nwp_advisory.py:65-75, 550-556`; `meta.json` (`deployed: emos`) | Only since **2026-11-04 14:03** (`meta.json` `refitted_at`). Before that the app served QRNN and Transformer (§4, risk 1). |
| Station PIT map (LOSO) for Tmax and Tmin; rain uncalibrated | ✅ | `served.py:272-289, 365-372`; `meta.json` (`calibration`) | Adopted only where the leave-one-station-out CRPS improves with DM p < 0.05. Rain calibration made CRPS worse (+0.057 mm, `served.json` `variables.precip.calibrated_minus_raw_crps`). |
| LightGBM, QRNN and Transformer exist but are not served | ◐ | `research/evaluate.py:108-115`; `research/deep.py` | Not served **now**. They were production models until 2026-11-04 14:03 (live log). The monthly re-evaluation can make them production again (risk 1). |
| Blocked CV (two-month blocks, 7-day buffer), clean 2026 hold-out, rolling origin | ✅ | `evaluate.py:133-139, 369-391, 393-410`; `served.py:254-258, 307-315` | The hold-out is open-ended, `date >= 2026-01-01`, and grows with every rebuild (risk 5). |
| Heat-day BSS −0.22 (Palakkad), −0.36 (Thrissur) | ✅ | `served.json` `variables.tmax.by_station.*.calibrated.events.heat_35.bss_vs_station_clim` | −0.219 and −0.361; Coimbatore +0.233. |

### Daily operation

| README claim | Verdict | Evidence | Note |
|---|---|---|---|
| `research.update` fetches, rebuilds pairs, verifies the live log, refits at 7+ data days, runs a full re-evaluation at 30+ days; lock file; log file | ✅ | `research/update.py:27-30, 146-156, 159-224` | With `meta["served"]` set, the refit is `served.main(["--deploy"])` (`update.py:68-72`). |
| Backend loads new models without a restart | ✅ | `nwp_advisory.py:53-97` | Reloads whenever the `meta.json` mtime changes. No check runs on what was loaded. |
| One forecast per location per day, with full distribution and model version, logged to `live_log.jsonl` | ◐ | `update.py:98-111`; `nwp_advisory.py:631-641` | Logged per day: the 19 quantiles, raw daily NWP per model, and the method names with `trained_through`. **Not** logged: distribution parameters, model artifact identity, code commit, initialisation time or retrieval time. 2026-11-04 has **two** scheduled runs. |
| App requests are logged too | ◐ | `nwp_advisory.py:500-501, 632` | Yes, but the district warm-up loop also logs as `"app"` (`backend/app.py:313-328`, `nwp_advisory.py:705-707`). Farmer traffic can't be separated from it. |
| `research.monitor` scores against ERA5 (~5 days) and Ogimet (1–2 days) | ◐ | `research/monitor.py:42-66, 88-106` | Works, but compares rain on different windows against ERA5 (risk 7) and reads the whole log into memory (`monitor.py:25`). |
| The prospective record started 2026-11-03 | ◐ | First `"scheduled"` line is 2026-11-03 (log profile) | `live_verification.json` counts issue days from **2026-10-29** (`first_issue`), so the "since 3 November" text (`frontend/src/i18n.js:19`) is fed older data. Thrissur and Coimbatore are first logged on **2026-11-04**. |
| Windows task at 07:00; missed runs start later | ✅ | `scripts/schedule_daily_update.ps1:9-14`; task query | `StartWhenAvailable=True`, `WakeToRun=False`, last run 2026-11-04 07:00:01 (result 0), `NumberOfMissedRuns 0`. |
| File storage; `MONGO_URI` optional | ✅ | `backend/auth.py:19, 62-82` | MongoDB holds user accounts only. No forecast data is in a database. |

---

## 3. Where the README and the code disagree

The code is the truth.

1. **`docs/specs/`.** `README.md:64` lists it, but it doesn't exist.
2. **AI advisor quota.** `README.md:173` says "about 7-10 questions a day"; `README.md:113` and the current one-call design (`backend/advisor_llm.py`) imply about 20 a day.
3. **Live log contents.** `README.md:135` says the log holds the "full distribution and model version". It holds 19 quantiles and method names; there is no model version identifier (§4, risk 8).
4. **Model updates.** `README.md:88-90` describes refits and re-evaluation but not that both **deploy** without a comparison gate (§4, risk 1).
5. **Accuracy page sources.** `README.md:116` says the page uses `/api/research/results`. It also reads `/paper-tables`, `/live`, `/served`, `/rain-truth` and `/experiments` (`frontend/src/components/PlainAccuracy.jsx:38-40`, `AnalysisResearch.jsx:42, 75, 101`).
6. **Rain window.** `README.md:25-26` gives station rain CRPS "4.187 vs 4.254–4.329 mm" without saying these forecasts use calendar-day rain scored against 08:30–08:30 gauge totals (§4, risk 7).

---

## 4. Risks 1–11: confirmed or dismissed

### Risk 1. Silent model replacement: **CONFIRMED**

**The weekly refit.** The `research.update` task (07:00 daily) calls `due()`:

- It refits when `pairs_end − trained_through ≥ 7` (`update.py:146-156`), then `refit()` runs `served.main(["--deploy"])` (`update.py:68-72`).
- `served.deploy(df)` fits EMOS on all pairs, writes `served.pickle` and then `meta.json` with `os.replace` (`served.py:375-398`).
- The backend sees the new `meta.json` mtime and loads it on the next request (`nwp_advisory.py:56-63`).

What validates the new model before it is served:

- Only the synthetic `self_check()` (`served.py:401-423, 430`).
- No forecast from the new model is compared with the model it replaces, on any data.
- The station PIT maps are copied from the old pickle (`served.py:380-382`). They were estimated on the **old** model's PITs, and the mismatch grows with every refit.

**The monthly re-evaluation.** When `metrics.json` is more than 30 days old (`update.py:28, 152`), `full()` runs `evaluate.main()` first (`update.py:137-138`):

- `evaluate.main()` writes `tmax/tmin/precip.pickle` for the method with the lowest **ERA5** CV CRPS (`evaluate.py:289, 416-418`).
- It then writes a fresh `meta.json` **without the `served` key** (`evaluate.py:428-430`).
- From that moment the backend serves QRNN, Transformer or LightGBM (`nwp_advisory.py:77-79`).
- EMOS returns only when `served.main()` finishes, after `experiments` and `rain_truth` (`update.py:139-142`).
- If any of those three steps fails, the swap is permanent and nothing reports it.

**`select_rain_method()`.** It can change the deployed rain method (`update.py:114-131`). It is no longer called (grep finds only its definition), but it logged a live switch on 2026-11-03 18:42 (`update_log.txt`).

**Evidence that this already happened.** On 2026-11-04 the live log contains three different production method sets (`live_log_profile.json`):

| Time (IST) | Production methods | Trained through | How it happened |
|---|---|---|---|
| before 03:08 | QRNN, QRNN, QRNN | 2026-10-24 | 2026-11-03 18:43 refit after the rain-method switch |
| 03:08 → 14:03 | QRNN (Tmax, Tmin), Transformer (rain) | 2026-10-28 | Automatic: the full re-evaluation ended with a refit (`update_log.txt` 03:07:29–03:08:45) |
| from 14:03 | EMOS ×3, served pack | 2026-10-28 | Manual `python -m research.served` (`meta.json` `refitted_at`) |

The 07:01 scheduled forecasts, the first prospective day for Thrissur and Coimbatore, were therefore issued by QRNN/Transformer, not by the model the paper describes.

**Could a worse model go live unnoticed?** Yes. Neither path compares the new model with the old one, and neither checks for corrupted inputs, such as a bad Open-Meteo batch or a SYNOP decoding change.

**Next automatic events under the current code:**

- **Weekly refit:** due on the first run where `pairs_end − 2026-10-28 ≥ 7`. `pairs_end` is about today − 7 (`fetch.py:272`), so that is about **2026-11-11 07:00**.
- **Monthly re-evaluation:** due when `metrics.json` (mtime 2026-11-04 02:12) is older than 30 days, about **2026-12-04 07:00**.

Fixes: O §4 (gate) and P WP7–WP8.

### Risk 2. The historical archive is a reconstruction: **CONFIRMED**

**What the Previous Runs API returns (S1, V).** Values are "aligned to fixed lead-time offsets of 1–7 days": `previous_day1` "returns the value predicted 24 hours before valid time", and `previous_day0` equals the live forecast. So one daily series draws on different runs for different hours.

**What the docs don't say.** The exact run chosen for each hour, whether values are reprocessed, and retention ("most models are archived from January 2024").

**A contradiction in the code.** `fetch.py:118-121` assumes the offsets are anchored to the **UTC day** ("a run up to 24 h newer" for the last 4 h of the 08:30 window). The documentation describes **hour-based** offsets. This should be tested against the Single Runs API before the docstring's caveat is repeated in the paper.

**Lead times differ between training and operation.** The estimate:

- **Operation.** At 07:00 IST (01:30 UTC) the newest runs are 18 UTC of the previous day for GFS and ICON, and **12 UTC** for ECMWF. Measured from each model's `meta.json` on 2026-11-04, the 00 UTC runs reached Open-Meteo at 08:07 UTC (ECMWF), 05:42 UTC (GFS 0.13°) and 08:01 UTC (GFS 0.25°). Lead-day 1 (IST day D+1 = 18:30 UTC D to 18:30 UTC D+1) is then 24.5–48.5 h after initialisation for GFS and ICON (**mean ≈ 36.5 h**) and 30.5–54.5 h for ECMWF (**mean ≈ 42.5 h**).
- **Reconstruction.** `previous_day1` is about 24 h before each valid hour; with 6-hourly runs that is 24–30 h, **mean ≈ 27 h**.
- **Assumption.** The provider picks the latest run initialised at least 24 h earlier, which the documentation doesn't spell out.
- **Consequence.** Operational lead N is about 10 h (GFS, ICON) to 16 h (ECMWF) older than research lead N, so research skill at each lead day slightly overstates operational skill. The archive must measure the real difference rather than assume it.

**What the new archive needs.** The Single Runs API (`run=YYYY-MM-DDTHH:MM`, UTC) returns one complete run by its initialisation time; most models are archived from **2 April 2026** (S4, V). The new archive must:

- store what was retrieved, with the run;
- label the Previous Runs data `reconstruction` and never `as_issued` (L §5);
- use Single Runs to backfill raw as-issued runs from 2026-04-02 (L §6).

### Risk 3. Forecasts lost when the PC is off: **PARTLY CONFIRMED**

**The record so far.** Since 2026-11-03 no scheduled issue day is missing (3 runs: 11-03 with 12 locations, 11-04 at 00:22 with 12, 11-04 at 07:01 with 14; `live_log_profile.json`, `update_log.txt`). But:

- Thrissur and Coimbatore, two of the three stations, have no prospective forecast for 2026-11-03.
- `update_log.txt` has no run on 2026-11-01 or 2026-11-02, before the record began. That shows the PC can be off for days.

**The scheduled task** (`scripts/schedule_daily_update.ps1:11-14`; task query):

- It runs at 07:00 local time with `StartWhenAvailable=True`, so a missed run starts at the next boot.
- `WakeToRun=False`: a sleeping laptop is not woken.
- A day with the PC off has **no as-issued farmer forecast**, and it can never be recovered as issued.

**Partial recovery.** Raw NWP runs can be recovered from the Single Runs archive (S4), if Open-Meteo keeps them. The served forecast can then be **recomputed** with the model version that was in production, labelled `backfilled`, never `as_issued`.

**Further hazards:**

- The repository sits inside **OneDrive** (`C:\Users\ASUS\OneDrive\...`). `live_log.jsonl` (28.6 MB) is appended continuously inside a synced folder, so conflict copies are possible (U; not observed).
- The full re-evaluation takes about 2.6 h (00:31 → 03:08, `update_log.txt`) on a machine that may sleep.

**Verdict.** A personal laptop is acceptable for research but **not** as the archive of record. L §8 recommends an always-on host.

### Risk 4. Initialisation time not recorded: **CONFIRMED**

**What the live path records.** It calls the Forecast API (`nwp_advisory.py:147-164`), which "stitches" each new run "to the previous run without gaps" (S6, V). Then:

- it records only `issued` = the IST date (`nwp_advisory.py:624, 635`);
- lead = IST calendar days after that date (`nwp_advisory.py:533-539`).

No initialisation time, retrieval timestamp or per-model run is stored.

**What runs are available at 07:00 IST.** 18 UTC of the previous day for GFS and ICON, and 12 UTC for ECMWF; no 00 UTC run is available yet. Measured from each model's `meta.json` on 2026-11-04: ECMWF's 00 UTC run was complete on Open-Meteo at 08:07 UTC.

**Two different forecasts on one issue day.** The two scheduled runs on 2026-11-04 (00:22 and 07:01 IST) were made from different cycles but share one `issued` date. `monitor.read_log` keeps the first one (`monitor.py:38-39`).

**Fix.** Request runs explicitly (Single Runs `run=`) or read each model's `last_run_initialisation_time` from Open-Meteo's metadata endpoint (S3, V), and compute `lead_hours = valid_time − init_time` (L §3, M §2).

### Risk 5. Leakage into the published results: **CONFIRMED (structural)**

**The hold-out is open-ended.** It is defined as `date >= "2026-01-01"` (`evaluate.py:394`; `served.py:254, 257`; `research/rain_truth.py:81-82`). Then:

- `pairs.csv.gz` is rebuilt on every run (`update.py:204`) from Previous Runs data up to today − 7 (`fetch.py:272`);
- November–December 2026 days therefore enter the "2026 hold-out", and new two-month CV blocks appear (`evaluate.py:135`).

**The paper's tables are rewritten automatically.** Every 30 days `full()` runs `evaluate`, `experiments`, `rain_truth`, `served` and `paper_tables` (`update.py:134-143`). These overwrite `metrics.json`, `experiments.json`, `rain_truth.json`, `served.json` and `paper_tables.md/.json`, the files the paper cites. The next rewrite is due about **2026-12-04**.

**Strict leakage.** The 2026 hold-out stays chronologically clean as it grows (trained < 2026, tested ≥ 2026). The problem is that the published numbers **drift without a decision**.

**Nothing is pinned to a commit.** `pairs.csv.gz` is tracked but modified (`git status`: `M research/data/pairs.csv.gz`), and every result file is untracked (`??`). None of the paper's numbers can be reproduced from a commit today.

**Cross-sectional overlap in the CV calibration (minor).** The LOSO station map for a test station is fitted on the other stations' PITs from **all** dates (`served.py:276-278`), including the same weather days at stations 50–100 km apart. The clean 2026 test fits the map on pre-2026 PITs only (`served.py:307-311`) and gives similar results (Tmax CRPS 0.854, 80% coverage 0.76, `served.json` `holdout_2026_calibrated`), so the effect is small. It should still be stated.

Fix: freeze and version the published datasets (O §1, P WP7).

### Risk 6. Mixed reference datasets: **PARTLY CONFIRMED**

No single number mixes ERA5 and station truth: `metrics.json` keeps `scores` (ERA5), `vs_station`, `vs_imd` and `scores_vs_nasa_power` apart. The labels and baselines mislead in four places:

- **Pooled stations labelled as one.** The Accuracy page titles the pooled three-station table "Checked against the Palakkad weather station" (`frontend/src/components/AnalysisResearch.jsx:175`), but the data pools Coimbatore, Palakkad and Thrissur (`evaluate.py:341`).
- **ERA5 baseline in a station table.** That table's "skill against the 1991–2020 average" uses the **ERA5** climatology (`evaluate.py:277-278`; `dataset.py:16-31`) as the baseline for station-referenced scores. The same mix appears in `paper_tables.md` Tables 1–2 ("CRPSS vs clim").
- **Two different "skill against climatology" figures.** `served.json` and `README.md:34` use a **station** climatology (`served.py:131-147`). Both are labelled the same way.
- **Different row sets on one chart.** The plain-language Accuracy view puts served-forecast MAE (`served.json`, station rows) next to raw-model MAE from `metrics.json` `vs_station` (`PlainAccuracy.jsx:42-66`). Both use station truth, but the rows differ (minor).

Fix: every metric carries `reference_source`, `reference_category` and `baseline` fields (N §4).

### Risk 7. Observation windows: **CONFIRMED**

**How each window is built:**

| Variable | Observation window (code) | Forecast window (code) | Match? |
|---|---|---|---|
| Rain, served model, rain_truth, official comparison, decisions | SYNOP 03 UTC 24 h total, labelled D−1 (`dataset.py:62-64, 89, 177`) = 08:30 IST D → 08:30 D+1 | Hourly UTC 04 UTC D … 03 UTC D+1 (`fetch.py:107-114`; `nwp_advisory.py:156-163`) | ✅ exact |
| Rain, **CV method comparison at stations and IMD** (`metrics.json` `vs_station`, `vs_imd`; paper Table 1; README headline; Holm family `paper_tables.py:419-424`) | 08:30 → 08:30 | IST calendar-day sum of hour-ending values ≈ 23:00 IST D−1 → 23:00 D (`fetch.py:72-79` with `timezone=TZ`; S6 "preceding hour sum") | ✗ about 14.5 of 24 h overlap |
| Rain, live monitor against ERA5 | ERA5 IST calendar day (`monitor.py:47-50`) | Logged rain is the 08:30 window (`nwp_advisory.py:535-537`) | ✗ |
| Rain against NASA POWER (`metrics.json` `scores_vs_nasa_power`) | MERRA-2 / GEOS-IT model rain (POWER API header, 4 Nov 2026), on POWER's daily time standard | IST calendar day | ✗ different day boundary, and the reference is a model analysis, not an observation |
| Tmax | "24 h maximum reported at 12 UTC" (17:30 IST), same day; 03 UTC fallback (`dataset.py:60, 76-78`) | Maximum of 24 hourly instants 00–23 IST (`fetch.py:72-79`; `nwp_advisory.py:160`) | ◐ both contain the afternoon peak; they differ when the previous evening was warmer than day D's afternoon (rainy days) |
| Tmin | 24 h minimum to 03 UTC (08:30 IST), same day (`dataset.py:61, 79`) | Minimum of hourly instants 00–23 IST | ◐ both contain the pre-dawn minimum; they differ when the evening of D is colder (after afternoon storms) |

**Ranking is unaffected, but the station Table 1 is invalid for rain.** All methods share the mismatch, so their ranking is comparable. As station rain verification, however, Table 1's rain rows (CRPS 4.187 vs 4.254–4.329) compare different accumulation periods (rule 7). The valid comparison already exists, `rain_truth.json` with IMD-trained models on the 08:30 window, and the paper should cite that one.

**Temperature mismatch is not yet measured.** Ogimet's 3-hourly SYNOP temperatures can measure how often the two windows give different values (M §3.2).

### Risk 8. The live log: **CONFIRMED**

From `docs/audit/analysis/live_log_profile.json`, read 2026-11-04 about 15:30:

- **Volume.** 3,300 lines, 28.6 MB, 8.7 KB per line; 1 torn line from before the log lock.
- **Sources.** 1,651 lines have **no `source` field** (old format, issued 2026-10-29 to 11-03); 1,608 `app`, 38 `scheduled`, 2 `push`. Since 2026-11-03 scheduled lines are distinguishable.
- **Farmer traffic is not.** The district warm-up loop (`app.py:313-328`) calls `district_overview` for 4 seasons × 14 locations every 20 minutes. Each call logs as `app` (`nwp_advisory.py:705-707, 500-501`).
  - **Volume estimate:** up to 56 lines a pass, 3 passes an hour, so about 4,000 lines (about 35 MB) a day.
  - **Test traffic:** `test_api.py` adds more `app` lines.
- **Never overwritten.** Writes are appends under a lock (`nwp_advisory.py:638-639`).
- **NWP inputs are partly traceable:**
  - stored: daily raw values per model (`day["raw"]`, `nwp_advisory.py:572`);
  - not stored: hourly inputs, initialisation times, retrieval time, request parameters, response hash, the distribution parameters (μ, σ), and the **rain window used**. That window changed during the log's life (`RAIN_WINDOW` is new in the working tree: `git diff HEAD -- research/config.py`).
- **Model identity** is only method names and `trained_through`. Three different production sets appear on one day (risk 1).
- **Scaling.** `monitor.read_log` reads the whole file into memory (`monitor.py:25`). At the estimated growth this breaks within weeks.

### Risk 9. Statistical power: **CONFIRMED and quantified**

**Method.** `docs/audit/analysis/power_analysis.py` reuses the saved out-of-fold station forecasts:

- `oof_stations.npz` for temperature; `oof_rain0830_stations.npz` for rain on the gauge window; `oof_served_stations.npz` for the served forecast.
- For each pair of models: the daily mean CRPS difference over the three stations and six leads (as `evaluate.significance` does).
- Long-run variance by Newey–West, lag 7 (as `metrics.diebold_mariano` does).
- Days needed for 80% power at two-sided α = 0.05: n = ((1.96 + 0.84) σ_LR / δ)².

| Comparison (station CRPS) | δ (mean daily difference) | σ_LR | Lag-1 autocorrelation | CV p (957 days) | Days needed | …with α = 0.05/15 (Holm-like) |
|---|---|---|---|---|---|---|
| Tmax EMOS − QRNN | −0.004 °C | 0.50 | 0.72 | 0.78 | ≈ 99,000 | ≈ 180,000 |
| Tmax EMOS − Transformer | −0.033 | 0.54 | 0.72 | 0.06 | ≈ 2,100 | ≈ 3,800 |
| Tmax EMOS − LightGBM | −0.049 | 0.37 | 0.70 | < 0.001 | 445 | 809 |
| Tmax EMOS − raw ensemble | −0.190 | 0.95 | 0.60 | < 0.001 | 195 | 354 |
| Tmax served (calibrated) − EMOS | −0.257 | 1.30 | 0.58 | < 0.001 | 203 | 368 |
| Tmin EMOS − QRNN | −0.036 | 0.24 | 0.41 | < 0.001 | 337 | 612 |
| Tmin EMOS − raw ensemble | −0.174 | 0.81 | 0.30 | < 0.001 | 171 | 309 |
| Rain (08:30) EMOS − MOS | −0.63 mm | 1.70 | 0.19 | < 0.001 | 58 | 105 |
| Rain EMOS − LightGBM | −0.19 | 2.45 | 0.33 | 0.02 | 1,374 | 2,496 |
| Rain EMOS − QRNN | −0.016 | 1.25 | 0.01 | 0.69 | ≈ 46,000 | ≈ 84,000 |

**What it means:**

- **Indistinguishable models.** EMOS and QRNN, and EMOS and the Transformer, can't be told apart by operational verification in any realistic time. The Tmax example in the brief (1.193 vs 1.197–1.243) needs 445 days for LightGBM and decades for QRNN.
- **Large effects.** Calibrated vs uncalibrated, and post-processed vs raw, need about 6–12 months.
- **The current live numbers.** On 2026-11-04 the Accuracy page shows a live MAE from 10 Tmax pairs (`research/results/live_verification.json`; `PlainAccuracy.jsx:83`) with no interval. It should show "not enough days yet" (N §5).
- **Assumptions.** The 2024–2026 day-to-day variability and effect sizes persist. "Days" means days with all three stations and six leads; fewer stations or leads need more days (`power_analysis.json` gives lead-1-only and Palakkad-only rows).

### Risk 10. Data licences: **PARTLY CONFIRMED (two items need written confirmation)**

| Source | Terms found | Grade | Implication for CropCast |
|---|---|---|---|
| Open-Meteo free API | Non-commercial only; < 10,000 calls a day, 5,000 an hour, 600 a minute; data CC BY 4.0; commercial = "subscriptions or display advertisements" (S2) | V | A free, ad-free public service qualifies. A client or commercial deployment needs a plan: "Standard" $29/month for 1M calls (S7, VC). **Attribution:** "Open-Meteo" appears in the UI (`frontend/src/pages/LandingPage.jsx`, `i18n_more.js`); check that it meets the CC BY 4.0 wording and licence link. |
| Open-Meteo Single Runs API | Endpoint and archive described; price not stated (S4). The free endpoint answered 252 requests without a key on 2026-11-04 | V/U | Daily use is about 84 calls. **Confirm** before a bulk backfill of about 18,000 calls (L §6). |
| ECMWF open data and AIFS | CC BY 4.0 with ECMWF terms; redistribution and commercial use allowed with attribution (S8) | V | Fine; attribute. |
| Copernicus ERA5 and ERA5-Land | CC BY 4.0 replaced the Copernicus licence on 2025-07-02 (S10) | V (ECMWF forum) | Fine; attribute C3S. |
| Ogimet | No licence or quota found; the homepage asks users not to request "grandes cantidades", says products are not for "misión crítica", © G. Ballester Valor; data mostly NOAA (S15) | V (what it says) | Current use is light (monthly requests, 20 s sleep, `fetch.py:237-247`). **Ask for written permission** before operational dependence; keep NOAA ISD as a fallback. |
| NASA POWER | Sources and latency documented (S11); licence not checked here | U | Low risk, but confirm. |
| IMD gridded rain; IMD AWS/ARG | Gridded rain downloadable (`fetch.py:256-268`), terms not checked. The public AWS/ARG portal was reported locked in May 2025, with data via the paid Data Supply Portal (S13) | U | CropCast doesn't redistribute raw IMD data; keep it that way. No free automatic-station feed exists. |
| KAU bulletins | Public PDFs; reuse terms not stated | U | Cite KAU; ask KAU if bulletins are republished. |

### Risk 11. Farmer privacy: **PARTLY CONFIRMED**

**The live log is clean.** It has no coordinates or identifiers: only verified-location forecasts are logged (`nwp_advisory.py:632`), and the profile found no coordinate or identity keys.

**Other stores hold field locations:**

| Store | Contents | Risk |
|---|---|---|
| `backend/push_subs.json` (`backend/push.py:5, 17, 67-71`; `farmer_tools.py:250-297`) | Browser push endpoint, a pseudonymous device identifier, with the **exact field lat/lon**, crop, season, sowing date, variety and language | Field location next to an identifier. Gitignored, but no retention rule; removed only on unsubscribe or push failure. |
| `backend/site_cache.json` (`backend/field_site.py:15, 177-200`) | Keys are field coordinates rounded to 4 decimals (about 11 m) for every field looked up | No identity, but no expiry. Gitignored. |
| `research/data/crop_reports.jsonl` (`farmer_tools.py:23`) | Has a `farmer_name` field (null so far), named place, sowing date and notes | **Not gitignored** (`.gitignore` lists `feedback.jsonl` but not `crop_reports.jsonl` or `loss_reports.jsonl`), so it could be committed. |
| In-memory IP rate limiter (`farmer_tools.py:30-36`) | IP addresses | Not persisted. ✅ |

**Design rule for the new archive.** Store only `location_id` (a supported location) or the NWP grid-cell ID. Never store request coordinates, and never anything that links a forecast to a person or device. Push subscriptions keep coordinates only as long as the subscription exists (L §9).

---

## 5. Scientific rules: compliance table

"Design enforcement" refers to the work packages in [P_implementation_roadmap.md](P_implementation_roadmap.md).

| # | Rule | Current code complies? | Evidence | Design enforcement |
|---|---|---|---|---|
| 1 | Never overwrite an archived forecast run | **Partly** | Live log is append-only (`nwp_advisory.py:638`); but `fc_*.csv` keep the last duplicate and are re-downloaded whenever a file is deleted (`fetch.py:5, 63-68`), and Ogimet keeps the last report per time (`fetch.py:251`) | Append-only tables: unique key `(provider, upstream_model, init_time, location, retrieval_seq)`; a database trigger rejects UPDATE and DELETE; raw payloads stored by content hash (L §4). Test: re-ingest is a no-op. |
| 2 | Never treat a forecast as an observation | **Partly** | Loss-report "evidence" is Open-Meteo `best_match` model weather, labelled model-estimated (`farmer_tools.py:346-356`; `README.md:127`); fine. The pairs table names ERA5 `obs_*` (`dataset.py:265`) | `source_category` is required on every observation; `model_derived` and `reanalysis` can never enter `station_direct`. Test: the category enum is checked at insert. |
| 3 | Never treat reanalysis as an independent station observation | **Partly** | Station verification is separate (`evaluate.py:330-361`), but the Accuracy page uses an ERA5 baseline under a station title (`AnalysisResearch.jsx:175`) | Every metric stores `reference_source` and `reference_category`; the dashboard requires them as filters (N §4). |
| 4 | Never use a future observation as input to a past forecast | **Yes** for features: NWP, lead, day of year, location and a 1991–2020 climatology (`evaluate.py:31-36`; `metrics.json` `features_static`) | — | Feature builder takes `as_of = init_time` and reads only rows with `publication_time ≤ as_of`. Leakage test (P WP7). |
| 5 | Never train on unverified or poor-quality observations | **Partly** | Range checks 5–50 °C and rain 0–600 mm (`dataset.py:55, 160-161`); ISD quality codes (`dataset.py:53`); no stored QC flags; ERA5T never re-fetched as final (`fetch.py:48-60`) | Only `verified` records enter training sets (O §2). QC rules in M §5. Revisions are tracked. |
| 6 | Never mix issue time and valid time | **Partly** | Pairs have valid date and lead but no issue or init time (`dataset.py:253-255`); the live log has `issued` and `date` but lead counts from the IST date, not from initialisation (`nwp_advisory.py:533-539`) | Separate columns `init_time_utc`, `issue_time_utc`, `retrieval_time_utc`, `valid_start_utc`, `valid_end_utc`; `lead_hours` computed. Test: lead from init. |
| 7 | Never compare different accumulation periods | **No** | §4 risk 7 (`metrics.json` rain at stations and IMD; monitor against ERA5; POWER) | `accumulation_window` is part of the match key; matching refuses unequal windows (M §3). Test: a mismatched window raises. |
| 8 | Never compare different units without conversion | **Yes** in practice: everything is °C and mm (ISD tenths converted, `dataset.py:54, 85`) | No unit columns | `unit` column plus a conversion table; matching requires equal canonical units (M §4). |
| 9 | Never evaluate a model on data used to train it | **Yes**, with disclosed caveats | Blocked CV, hold-out and rolling origin (`evaluate.py:133-139, 369-410`). LightGBM was tuned on 2025 inside the CV (disclosed in `metrics.json` `tuning_note`). LOSO map uses same-period data (risk 5) | The registry stores the training period; the gate evaluates only after `trained_through + 7 days` (O §4). |
| 10 | Never leak information across temporal validation boundaries | **Partly** | 7-day buffer (`evaluate.py:138`); hold-out open-ended and drifting (risk 5); LOSO map cross-sectional (risk 5) | Frozen dataset versions with closed date ranges (O §1). Test: train and test windows don't overlap within the buffer. |
| 11 | Never promote a model on training performance alone | **No** | Weekly refit deploys without evaluation (`served.py:375-398`); monthly `evaluate` deploys the best ERA5 CV method (`evaluate.py:289, 412-430`) | Promotion only via `registry promote` after the gate (O §4). |
| 12 | Never assume lower overall error means better extreme-rain performance | **Partly** | `evaluate` picks by overall CRPS (`evaluate.py:289`); extremes are reported (`served.py:327-333`) but not gated | Extreme-rain Brier and hit-rate criteria are protected categories (O §4). |
| 13 | Never replace a production model silently | **No** | §4 risk 1; three production sets on 2026-11-04 | `production.json` pointer changed only by a logged command; the backend refuses an unregistered artifact (O §5). |
| 14 | Never discard historical model performance | **No** | `metrics.json`, `served.json` and `paper_tables.*` are overwritten monthly; `live_verification.json` daily (`evaluate.py:434`; `served.py:438`; `monitor.py:105`); results are untracked in git | `model_performance_daily` is append-only; every evaluation run gets an ID; results are versioned (O §5). |
| 15 | Never claim improved accuracy without a statistically defensible comparison | **Partly** | The paper uses DM with Holm (`paper_tables.py:146-154, 416-431`). The app shows a live "within x °C" from 10 pairs without an interval, with a "since 3 November" text that counts older days (`PlainAccuracy.jsx:83`; `i18n.js:19`) | Minimum-sample rules and CIs on every displayed metric; ranking claims only after the paired test (N §5). |

---

## 6. Other findings

1. **Free-tier load from the warm-up loop.**
   - **Upstream calls:** the NWP cache lasts 30 minutes (`nwp_advisory.py:113`) and each location needs 3 calls (`nwp_advisory.py:150, 157, 211`), so the loop makes about 42 calls every 40 minutes, roughly **1,500 calls a day**. That is about 15% of the free 10,000 (S2), before any farmer traffic. Estimate; Open-Meteo counts calls fractionally by variables (S7).
   - **Log volume:** it also accounts for most of the live log (risk 8).
2. **Tests write to production data.** `backend/test_api.py` writes to production files (§1). Tests should run against a temporary `LOG` path and push-subscriptions file.
3. **Dead code that can still change production.** `select_rain_method()` (`update.py:114-131`) would change production if re-connected. Delete it, or put it behind the gate.
4. **ERA5T is never refreshed.** It is taken about 5 days behind real time and never replaced by final ERA5. Copernicus overwrites ERA5T about two months later and warns that data younger than three months can be revised (S9, V). `_missing_ranges` only extends the ends of each file (`fetch.py:48-60`).
5. **Open-Meteo's "raw" model values are processed.**
   - Temperature is downscaled to a 90 m elevation model by default, on a "land" grid cell with similar elevation (S6, V).
   - `dataset.py:281-283` already notes this.
   - CropCast trains and serves on the same processed values, which is consistent. The archive must still record `elevation` and `cell_selection` and the returned grid-cell centre, so that a provider change is detectable (L §3).
6. **An upstream model upgrade inside the hold-out.** Open-Meteo notes that ECMWF IFS runs from 2026-05-12 06 UTC use IFS Cycle 50R1 (S4, V). This falls inside the 2026 hold-out; drift monitoring must log such events (O §3).
7. **The weakest live-relevant result.** In the rolling-origin test (quarterly retraining, 2025-01-01 to 2026-10-28) uncalibrated EMOS Tmin at the stations is not better than the ERA5 climatology: CRPS 0.688 vs 0.685 (`metrics.json` `rolling_origin.vs_station.tmin`). The served Tmin is station-calibrated (CV 0.556, `served.json`). The live dashboard must show this kind of result as plainly as the good ones.
