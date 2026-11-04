"""Long-term rainfall of the study area's two IMD sub-divisions (Kerala; Tamil Nadu, which includes Coimbatore), for
the paper's study-area section. Source: India Meteorological Department, sub-divisional monthly rainfall 1901-2017,
from the Open Government Data Platform India (data.gov.in, Government Open Data License - India).

  python -m research.climate_context    writes research/results/climate_context.json
"""
import json

import pandas as pd

from .config import PROCESSED, REPO, RESULTS

SOURCE = PROCESSED / "imd_subdivision_rainfall_1901_2017.csv"  # downloaded from data.gov.in on 4 November 2026


def summary(df, subdivision):
    s = df[df.SUBDIVISION == subdivision]
    annual = s.ANNUAL.mean()
    return {"years": [int(s.YEAR.min()), int(s.YEAR.max())], "n_years": int(len(s)), "missing_values": int(s.isna().sum().sum()),
            "annual_mean_mm": round(float(annual), 1), "annual_sd_mm": round(float(s.ANNUAL.std()), 1),
            "jun_sep_share": round(float(s.JJAS.mean() / annual), 3), "oct_dec_share": round(float(s.OND.mean() / annual), 3),
            "oct_dec_cv": round(float(s.OND.std() / s.OND.mean()), 3)}


def main():
    df = pd.read_csv(SOURCE)
    out = {"source": "India Meteorological Department, sub-divisional monthly rainfall 1901-2017, Open Government Data "
                     "Platform India (data.gov.in), accessed 4 November 2026",
           "file": SOURCE.relative_to(REPO).as_posix(),
           "note": "Shares are ratios of the mean seasonal to the mean annual total over all years.",
           "subdivisions": {s: summary(df, s) for s in ("Kerala", "Tamil Nadu")}}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "climate_context.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["subdivisions"], indent=1))


if __name__ == "__main__":
    main()
