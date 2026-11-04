# Spot check of the parsed KAU bulletin forecasts

**What was checked:** the official IMD district forecasts that `research/fetch_bulletins.py` parsed from KAU agromet
advisory bulletins (`research/datasets/paper_v1/kau_bulletin_forecasts.csv`, 1,749 rows from 211 bulletins). Five
bulletins were drawn at random (`drop_duplicates('source').sample(5, random_state=2026)`). For each, the 5-day rain,
maximum and minimum temperature were compared with the table in the bulletin PDF (`research/data/raw/kau/`).

**When and by whom:** 5 November 2026, by reading the PDFs with Claude (Anthropic), the AI assistant used in this
project. The author should repeat the check on a few bulletins of their own choosing.

**Result:** all 75 values matched (5 bulletins × 5 days × 3 variables), across both bulletin layouts (the 2025 KAU
layout and the 2026 Gramin Krishi Mausam Sewa layout).

| Bulletin (PDF) | District | Issued | Valid days | Rain (mm) | Tmax (°C) | Tmin (°C) | Match |
|---|---|---|---|---|---|---|---|
| tsr_eng_32_bullettin_12.08.2025.pdf | Thrissur | 2025-08-12 | 13–17 Aug 2025 | 8, 7, 7, 8, 6 | 30 × 5 | 23 × 5 | 15/15 |
| pkd_eng_39_vab_bullettin_26.09.2025.pdf | Palakkad | 2025-09-26 | 27 Sep – 1 Oct 2025 | 3, 2, 1, 2, 1 | 31 × 5 | 24 × 5 | 15/15 |
| pkd_eng_42_vab_bullettin_17.10.2025.pdf | Palakkad | 2025-10-17 | 18–22 Oct 2025 | 2, 2, 3, 2, 1 | 31, 31, 31, 30, 30 | 25, 25, 25, 24, 24 | 15/15 |
| thrissur_e_29.pdf | Thrissur | 2026-05-08 | 9–13 May 2026 | 2, 1, 2, 1, 1 | 34, 35, 35, 35, 35 | 25 × 5 | 15/15 |
| thrissur_e_58.pdf | Thrissur | 2026-10-30 | 31 Oct – 4 Nov 2026 | 0.2, 0.1, 0.8, 1.2, 0.4 | 34, 35, 35, 34, 34 | 23, 24, 23, 23, 23 | 15/15 |

Every parsed row also keeps the URL of its source bulletin (`source` column), so any value can be traced to its PDF.

## Counts used in the paper (5 November 2026)

- **Bulletins:** 350 bulletin PDFs (208 for Palakkad, 142 for Thrissur), issued on 211 dates from 30 August 2024 to
  30 October 2026. The `bulletins` field of `paper_tables.json` (211) counts issue dates, not bulletins. It is left as it is,
  so the frozen tables still reproduce exactly.
- **Matched forecasts:** the official comparison has 1,652–1,701 matched forecasts (station × valid date × lead) on
  720–741 dates (`n` and `n_days` in `paper_tables.json`).
- **Rain events in the official comparison:** ≥ 2.5 mm, 526 forecasts on 382 station days; ≥ 35.5 mm, 121 forecasts on 90
  station days; ≥ 64.5 mm, 45 forecasts on 31 station days. Bulletins overlap in time, so one day can appear at two leads.
- **Heavy rain in the served-forecast evaluation:** 264 forecasts (`served.json`, `extremes.n_days_64_5`, which counts
  forecasts) on 44 station days with at least 64.5 mm over the six leads.
- **Table 1:** 957 / 949 / 654 are days (dates with a station observation), not station-days (2,845 and 2,744 for Tmax and
  Tmin).
