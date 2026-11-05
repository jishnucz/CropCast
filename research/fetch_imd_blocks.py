"""IMD's official block-level forecast for Kerala (five days: rain, maximum and minimum temperature, humidity, wind,
cloud) from the Meteorological Centre Thiruvananthapuram. IMD replaces the PDF every day and keeps no archive, so this
keeps each issue: the text of the pages with Palakkad and Thrissur district blocks (research/data/raw/imd_block/,
gitignored; the full file's SHA-256 goes with every row) and the parsed rows in research/data/imd_block_forecasts.csv.

Twelve Palakkad blocks are CropCast locations, so the official forecast at the same scale as ours can be verified
the same way (the paper compares the district forecasts in the KAU bulletins). In the first issues seen (Nov 2026)
temperature, humidity and wind were identical across the district's blocks; only rain varied.

Usage: python -m research.fetch_imd_blocks     (research.update runs it every day)
"""
import datetime as dt
import gzip
import hashlib
import io
import re
import sys

import pandas as pd
import requests
from pypdf import PdfReader

from .config import PROCESSED, RAW

URL = "https://mausam.imd.gov.in/thiruvananthapuram/mcdata/blocklevelforecast.pdf"
OUT = PROCESSED / "imd_block_forecasts.csv"
FOLDER = RAW / "imd_block"
HEAD = {"User-Agent": "CropCast research (MTech project); one request a day"}
DISTRICTS = ("PALAKKAD", "THRISSUR")
BLOCKS = {"ALATHUR": "Alathur", "ATTAPPADI": "Attappadi", "CHITTUR": "Chittur", "KOLLENGODE": "Kollengode",
          "KUZHALMANNAM": "Kuzhalmannam", "MALAMPUZHA": "Malampuzha", "MANNARKAD": "Mannarkad", "NEMMARA": "Nenmara",
          "OTTAPPALAM": "Ottapalam", "PALAKKAD": "Palakkad", "PATTAMBI": "Pattambi", "TRITHALA": "Thrithala"}
COLS = ["issued", "date", "lead", "district", "block", "location", "rain_mm", "tmax", "tmin", "rh_1", "rh_2", "wind_kmph",
        "wind_deg", "cloud_octa", "pdf_sha256"]
NUM = r"(-?\d+(?:\.\d+)?)"
ROW = re.compile(rf"^\s*(\d{{4}}-\d{{2}}-\d{{2}})\s+({'|'.join(DISTRICTS)})\s+([A-Z][A-Z .()-]*?)" + rf"\s+{NUM}" * 8 + r"\s*$")
ISSUED = re.compile(r"DATED\s+(\d{2})\.(\d{2})\.(\d{4})")


def parse(texts, sha):
    """Rows of COLS from the pages' layout text; also the number of district lines that did not parse."""
    issued = next((dt.date(int(m[3]), int(m[2]), int(m[1])) for t in texts for m in [ISSUED.search(t)] if m), None)
    if issued is None:
        raise ValueError("no 'DATED dd.mm.yyyy' in the forecast")
    rows, bad = [], 0
    for t in texts:
        for line in t.splitlines():
            if not re.match(rf"\s*\d{{4}}-\d{{2}}-\d{{2}}\s+({'|'.join(DISTRICTS)})\b", line):
                continue
            m = ROW.match(line)
            if not m:
                bad += 1
                continue
            date, district, block = dt.date.fromisoformat(m[1]), m[2], m[3].strip()
            vals = [float(x) for x in m.groups()[3:]]
            rows.append([issued.isoformat(), date.isoformat(), (date - issued).days, district, block,
                         BLOCKS.get(block, "") if district == "PALAKKAD" else "", *vals, sha])
    return issued, rows, bad


def main(get=requests.get):
    r = get(URL, headers=HEAD, timeout=120)
    r.raise_for_status()
    sha = hashlib.sha256(r.content).hexdigest()
    reader = PdfReader(io.BytesIO(r.content))
    keep, texts = [], []
    for i, page in enumerate(reader.pages):
        t = page.extract_text(extraction_mode="layout")
        if i == 0 or any(d in t for d in DISTRICTS):
            keep.append(i)
            texts.append(t)
    FOLDER.mkdir(parents=True, exist_ok=True)
    try:
        issued, rows, bad = parse(texts, sha)
        if not rows:
            raise ValueError(f"issue of {issued}: no Palakkad or Thrissur rows parsed ({bad} lines did not parse)")
    except ValueError:
        (FOLDER / f"unparsed_{sha[:12]}.pdf").write_bytes(r.content)  # the whole file, to see what changed
        raise
    old = pd.read_csv(OUT, dtype=str) if OUT.exists() else pd.DataFrame(columns=COLS)
    if issued.isoformat() in set(old.issued):
        return f"issue of {issued} already kept"
    # the kept pages as text (the PDF's embedded fonts make even four pages ~1 MB); the full file's hash is on every row
    with gzip.open(FOLDER / f"{issued}_{sha[:12]}.txt.gz", "wt", encoding="utf-8") as f:
        f.write("\f".join(f"[page {i + 1}]\n{t}" for i, t in zip(keep, texts)))
    new = pd.DataFrame(rows, columns=COLS)
    tmp = OUT.with_name(OUT.name + ".tmp")
    pd.concat([old, new.astype(str)], ignore_index=True).to_csv(tmp, index=False)
    tmp.replace(OUT)
    return f"issue of {issued}: {len(rows)} rows ({sum(new.location != '')} at CropCast locations), {bad} lines unparsed"


def self_check():
    page = ("BLOCK LEVEL FORECAST FOR NEXT FIVE DAYS FOR KERALA AND LAKSHADWEEP DATED 04.11.2026\n"
            "2026-11-05   PALAKKAD     ALATHUR      9.4   34  25  90  65  5  70  8\n"
            "2026-11-06   PALAKKAD     NEMMARA      23.3  33  24  85  75  6  70  8\n"
            "2026-11-07   THRISSUR     CHALAKKUDY   4.0   33  24  85  75  6  70  8\n"
            "2026-11-08   PALAKKAD     PATTAMBI\n"
            "2026-11-05   MALAPPURAM   WANDOOR      13.8  33  25  90  70  5  70  8\n")
    issued, rows, bad = parse([page], "x")
    assert issued == dt.date(2026, 11, 4) and len(rows) == 3 and bad == 1, (issued, rows, bad)
    assert rows[0][2] == 1 and rows[0][5] == "Alathur" and rows[0][6] == 9.4 and rows[0][7] == 34.0, rows[0]
    assert rows[1][5] == "Nenmara" and rows[2][5] == "", rows  # NEMMARA is CropCast's Nenmara; Thrissur blocks unmapped
    print("fetch_imd_blocks self-check passed")


if __name__ == "__main__":
    self_check() if sys.argv[1:] == ["self-check"] else print(main())
