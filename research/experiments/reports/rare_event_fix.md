# Hazard-method selection fix

**Bug (fixed 2026-10-30).** `research/experiments.py` picked each hazard's deployed method from
`qrnn_quantiles`, `logistic` and `lgbm_clf` only, so the raw ensemble and MOS quantiles could never be chosen even when
they scored best. It now compares all five methods (`ALL_METHODS`) and the backend can serve each of them
(`raw_ens` at inference from the three raw forecasts).

**Correction.** An earlier version of this note claimed the raw ensemble was the best heavy-rain method and that the fix
raised heavy-rain Brier skill by 1425%. That was based on the 22-month record and partly on numbers that were not taken
from a result file. On the 32-month record (2024-03 onward) the selection is:

| Hazard | Chosen | BSS | Raw ensemble BSS |
|---|---|---|---|
| Heavy rain ≥ 64.5 mm | logistic | 0.102 | 0.070 |
| Rain ≥ 35.5 mm | logistic | 0.185 | 0.133 |
| Heat ≥ 35 °C | MOS quantiles | 0.306 | 0.012 |
| Heat ≥ 36 °C | MOS quantiles | 0.361 | 0.024 |
| Dry day | logistic | 0.253 | 0.032 |

Source: `research/results/experiments.json`. The fix itself stands: with a complete candidate list the selection is
correct whichever method wins. See `docs/research/FINAL_REMEDIATION_REPORT.md`.
