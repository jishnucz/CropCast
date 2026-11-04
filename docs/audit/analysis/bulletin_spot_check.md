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
