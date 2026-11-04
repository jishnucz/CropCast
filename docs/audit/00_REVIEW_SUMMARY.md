# Review summary: CropCast audit and design for continuous verification

4 November 2026. Audit and design only: no production code, data, models or schedules were changed. The detail is in the lettered documents:

| Document | Contents |
|---|---|
| [Q](Q_current_state_audit.md) | Current-state audit, risks, rule-compliance table |
| [K](K_competitor_benchmark.md) | Competitors, gap analysis, product roadmap, sources |
| [L](L_daily_ingestion_architecture.md) | Archive and ingestion, storage |
| [M](M_verification_engine.md) | Matching and verification |
| [N](N_operational_dashboard.md) | Dashboard |
| [O](O_continuous_learning.md) | Versioning, retraining, the promotion gate, drift, the registry |
| [P](P_implementation_roadmap.md) | Eight work packages |

## Status: done on 4 November after your go-ahead

| Item | What changed |
|---|---|
| S1: no automatic deployment | `research/update.py` only reports a due refit or re-evaluation; `--refit` / `--full` run them. `evaluate.py` no longer switches production away from the served pack. The unused rain-method switcher is deleted |
| S2: frozen paper | `research/datasets/paper_v1/` (data); `research/results/frozen/pre_audit_2026-11-04/` (results as found) and `paper_v1/` (corrected results the manuscript cites). Each has a SHA-256 manifest (`python -m research.freeze verify <folder>`). `python -m research.reproduce paper_v1` regenerates `paper_tables.json` from the frozen copy and matches every number within 1e-9; with `CROPCAST_DATASET=paper_v1` every paper script reads the frozen copy and writes only to a workspace |
| S3: clean live log | The warm-up loop is not logged. Tests write only to a temporary folder. Each line now records its rain window, refit time and log time. The monitor scores scheduled issues only, and rain on the 08:30 window, including ERA5 |
| S4: as-issued archive | `research/archive_raw.py`: append-only and content-addressed. 252 runs since 1 Nov 12 UTC archived. Task "CropCast raw archive" at 14:30 and 02:30. The 07:00 issue archives the responses it used |
| Paper | The station rain comparison is now on the gauge window (Table 1, Figure 2, text, Holm family, README, Q&A). Three limitations added. PDF (21 pages), Overleaf zip and Word rebuilt |
| Privacy | Push field points rounded to about 1 km; site cache expires after 30 days; no names stored with crop reports; report files gitignored |
| Accuracy page | The station table names three stations and its ERA5 baseline; mismatched rain tables removed; the live line waits for 30 days (four languages) |

**Second round (4 November, after "commit and continue"):** committed on branch `scientific-remediation`.

| Package | What exists now | Shortcuts still open |
|---|---|---|
| WP1 archive | `archive/cropcast.db` (`research/verify/db.py`): append-only by trigger. Model runs from the raw archive; the 07:00 issue with its raw inputs, which now carry run times from each model's metadata | Done later the same day: shadow MOS, LightGBM, QRNN and Transformer (`research/shadow.py`) run at every 07:00 issue and are verified as `shadow:<method>`, never shown to farmers |
| WP2 observations | Ogimet SYNOP: raw report texts plus decoded maximum, minimum, 08:30 rain, humidity, wind and pressure, with QC flags; a corrected report is a new revision | ERA5 added (reanalysis category, every location, exact windows, revisions). IMERG Late added as `imerg_late` (satellite_estimate, RAIN_0830 from 48 half-hours, every location, deadline 3 days; `research/verify/imerg.py`); it runs once the GES DISC data archive is approved in the Earthdata account. NASA POWER rain turned out to be MERRA-2 / GEOS-IT model output, not IMERG (API header, 4 Nov), so it is not used as an observation |
| WP3 matching | Exact windows only, plus the declared approximate class for the served IST-day temperature; status history; deadline rejection; nothing estimated (`research/verify/match.py`) | observation_received and qc_pending are not written separately |
| WP4 metrics | MAE, RMSE, bias, CRPS, PIT, interval hits, event pairs; summaries with block-bootstrap CIs and the 30/90-day rules; paired comparisons with DM and days-needed (`research/verify/report.py`) | Computed on request (no pre-aggregated daily table) |
| WP5 dashboard | `backend/verify_api.py` (`/api/verify/status, daily, summary, compare`); "The live record" section on the Accuracy page | Charts (series, reliability, map) come once data accumulates |
| WP6 drift | Alerts for silent stations, changed grid cells, missing models, a bias CUSUM after 30 days, and 80% coverage outside 0.70–0.90 over 60 days (≥ 100 pairs); listed on the live record | Seasonal skill drift; owner notification |
| WP7 retraining | `research/experiments_cadence.py` on the frozen 2026 hold-out. **Result:** every Tmax refit during 2026 was significantly worse at the stations (+0.04 to +0.21 °C CRPS); for Tmin only a 365-day sliding window helped (−0.029 °C). Refits must be gated, never automatic (O §3.3) | None: the 2026 hold-out is closed (2026-01-01 to 10-28, `config.HOLDOUT`) in every research script |
| WP8 gate | `research/registry.py` and `promotion_criteria.yaml`; production.json with hash-checked loading; refits are candidates; promotion needs the gate or a logged override; rollback (`research/test_registry.py`) | None in code: the skill test replays champion and candidate on the archived 07:00 inputs (`registry.skill`); it reports insufficient data until 90 station days exist after both training cut-offs plus 7 days |

**Not done** (needs you): D4 host, D8 contacts (Open-Meteo bulk backfill, Ogimet, KAU/KSDMA), D6 criteria review.

## The most important findings

1. **The production model changes with no comparison.** On 4 November 2026 farmers were served by three different model sets: QRNN; QRNN with Transformer rain; then EMOS. Only the first change was automatic. Under the current code, a weekly refit redeploys EMOS unchecked (next about **11 Nov**). A monthly re-evaluation switches production to the best ERA5-scored neural model for hours, or permanently if a later step fails (next about **4 Dec**). (Q risk 1)
2. **The paper's numbers are not frozen.**
   - The 2026 hold-out is open-ended (`date >= 2026-01-01`).
   - The monthly run rewrites `metrics.json`, `served.json`, `rain_truth.json` and `paper_tables.md`.
   - None of the results files are committed to git. (Q risk 5)
3. **One paper table compares rain on different windows.** The station method comparison (Table 1 rain rows; the README's "4.187 vs 4.254–4.329 mm") scores calendar-day forecasts against 08:30–08:30 gauge totals, which overlap by about 14.5 of 24 hours. The correct comparison already exists in `rain_truth.json`. The live ERA5 rain check and the NASA POWER rain check have the same problem. (Q risk 7)
4. **There is no as-issued archive yet.** All history is a Previous Runs reconstruction. The live log records no initialisation times or model artifacts, and it mixes warm-up and test traffic with farmer requests (28.6 MB in a week). The prospective record has 2 scheduled days, and Thrissur and Coimbatore start on 4 Nov. (Q risks 2, 4, 8)
5. **Seven months of genuinely issued forecasts may be recoverable.** Open-Meteo's Single Runs API holds individual runs from 2 April 2026, so raw model forecasts as issued could be backfilled for about seven months, if the free tier allows it. (L §6)
6. **Live data can't separate similar models.** At the stations, EMOS against QRNN (Tmax) needs about 99,000 days of daily records; against LightGBM about 445; post-processed against raw about 6 months. The dashboard must say "no detectable difference yet" rather than rank them. (Q risk 9)
7. **This PC can't be the archive of record.** The scheduled task doesn't wake the machine, and the repository sits inside OneDrive. An always-on host costs about €6 a month as listed, or nothing on an institutional server. (Q risk 3; L §8)
8. **Licences and privacy.**
   - Open-Meteo's free tier is fine while CropCast stays non-commercial, with CC BY 4.0 attribution.
   - Ogimet states no licence, so ask permission.
   - IMD's automatic-station data is not openly available.
   - The live log has no personal data, but `push_subs.json` keeps exact field coordinates next to a device push endpoint, and `crop_reports.jsonl` is not gitignored. (Q risks 10, 11)
9. **The competitive advantage is real but fragile.** No competitor found publishes probabilistic forecasts verified at IMD stations against the official IMD district forecast, with the farm decisions verified as shown. That only stays true if the live record keeps it true. (K §3)

## Decisions for you

| # | Decision | Recommendation | Deadline |
|---|---|---|---|
| D1 | Stop automatic deployment (P S1) | Yes | Before **11 Nov** |
| D2 | Freeze `paper_v1` (P S2); in the paper, take the rain method comparison from `rain_truth.json` and label the climatology baselines | Yes | Before **4 Dec** |
| D3 | Label warm-up and test traffic; start the raw archiver now, as extra tasks on this PC until a host exists (P S3, S4) | Yes | Now |
| D4 | Archive host: an institutional server, about €6/month VM, or PC only | Institutional if available, else the VM | WP1 start |
| D5 | Storage: SQLite plus raw files plus Parquet exports; PostgreSQL later (L §10) | Yes | WP1 |
| D6 | Promotion criteria defaults (O §4.3): margins 0.03 / 0.02 °C and 0.10 mm; protected cells; extremes; decisions | Review the values | WP8 |
| D7 | Replace weekly refits with gated quarterly candidates, and run the cadence experiment (O §3.3) | Yes | WP7 |
| D8 | You contact Open-Meteo (Single Runs use and backfill), Ogimet (permission), KAU and KSDMA (station data) | Yes | Now |
| D9 | Product order: R1–R2 first; start archiving ensembles now (R3); defer NDVI and SMS until the live record exists (K §4) | Yes | — |

## Open questions

1. Does IMD's 12 UTC SYNOP maximum cover 24 hours or only daytime? It decides the Tmax window (M §3.1).
2. Is the Single Runs API within Open-Meteo's free non-commercial tier, and how long are runs kept?
3. How does Previous Runs pick the run for each hour? The docs describe hour-based offsets; `research/fetch.py:118-121` assumes the UTC day. A test is possible with Single Runs.
4. Will CropCast stay free and ad-free? A client or commercial deployment needs an Open-Meteo plan.
5. Can KAU supply Palakkad-area station data, and pest-surveillance records for validating the disease rules?
6. Should the paper be revised now (Table 1 rain rows, baseline labels, the cross-sectional caveat on the station calibration), or after `paper_v1` is frozen?

**Next step after approval:** S1–S4, then WP1, with the WP7 freeze in parallel (P).
