"""Collect the official district forecasts farmers receive: IMD's medium-range forecast as printed in Kerala
Agricultural University's agromet advisory bulletins (Palakkad and Thrissur, English editions).

Walks https://kau.in/aas-bulletin?date=YYYY-MM-DD, downloads each bulletin PDF once into research/data/raw/kau/,
and extracts the 5-day table (rainfall, maximum and minimum temperature) into research/data/kau_bulletin_forecasts.csv.

Usage: python -m research.fetch_bulletins [--start 2024-03-01]
"""
import argparse
import datetime as dt
import io
import re
import time

import pandas as pd
import requests

try:  # kau.in sends an incomplete certificate chain; the OS trust store (as curl and browsers use) completes it
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

from .config import PROCESSED, RAW

INDEX = "https://kau.in/aas-bulletin"
DISTRICTS = {"Palakkad": ("pkd_eng", "palakkad_e"), "Thrissur": ("tsr_eng", "thrissur_e", "tcr_e")}
OUT = PROCESSED / "kau_bulletin_forecasts.csv"
HEAD = {"User-Agent": "CropCast research (MTech project); one request per page"}
DATE = r"(\d{2})[./-](\d{2})[./-](\d{4})"
ISO = r"(\d{4})-(\d{2})-(\d{2})"  # the Gramin Krishi Mausam Sewa layout used from late 2025


def _dates(line):
    # ISO first: the portal runs dates together ("2025-12-032025-12-04"), where dd-mm-yyyy would match "25-12-0320"
    out = [dt.date(int(y), int(m), int(d)) for y, m, d in re.findall(ISO, line)]
    return out or [dt.date(int(y), int(m), int(d)) for d, m, y in re.findall(DATE, line)]


def pdf_links(day):
    r = requests.get(INDEX, params={"date": day.isoformat()}, headers=HEAD, timeout=60)
    r.raise_for_status()
    links = set(re.findall(r'href="(https://[^"]+/aasreports/[^"]+\.pdf)"', r.text))
    out = []
    for u in links:
        name = u.rsplit("/", 1)[-1].lower()
        for district, prefixes in DISTRICTS.items():
            if name.startswith(prefixes) and "_mal" not in name and "_m_" not in name:
                out.append((district, u))
    return out


def parse(text):
    """The 5-day table: header with dates, then rows for rainfall and max/min temperature (first 5 numbers each)."""
    flat = re.sub(r"[ \t]+", " ", text)
    dates = []
    for line in flat.splitlines():
        found = _dates(line)
        if len(found) >= 4:
            dates = found[-5:]
            break
    if not dates:
        return None

    def row(*alternatives):
        for line in flat.splitlines():
            low = line.lower().replace(" ", "")
            if any(all(k in low for k in keys) for keys in alternatives):
                nums = re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)(?![\d.])", line.split(")")[-1] if ")" in line else line)
                if len(nums) >= len(dates):
                    return [float(x) for x in nums[:len(dates)]]
        return None

    rain = row(("rainfall",))
    tmax, tmin = row(("maximum", "temperature"), ("tmax",)), row(("minimum", "temperature"), ("tmin",))
    if not (rain and tmax and tmin):
        return None
    return pd.DataFrame({"date": dates, "rain": rain, "tmax": tmax, "tmin": tmin})


def issued_from(url, text):
    m = re.search(r"issued\s*on\s*:?\s*" + ISO, text, re.I)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"dated\s*:?\s*" + DATE, text, re.I) or re.search(DATE, url)
    return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def self_check():
    """Both bulletin layouts, from real bulletins (39/2025 and the 2025-11-14 portal edition)."""
    old = ("Dated 30.09.2025\nWeather parameters 01.10.2025 02.10.2025 03.10.2025 04.10.2025 05.10.2025\n"
           "Rainfall (mm) 0.2 0.1 0.2 0.1 0.1\nMaximum temperature (C ) 31 31 31 31 31\n"
           "Minimum temperature (C ) 24 24 24 24 24\n")
    new = ("Date : 2025-11-14\nWeather Forecast of District PALAKKAD (Kerala) Issued On : 2025-11-14 (Valid Till 08:30 IST)\n"
           "Parameter 2025-11-152025-11-16 2025-11-172025-11-182025-11-19\nRainfall(mm) 0.2 0.1 1.0 0.1 0.1\n"
           "Tmax(C) 33.0 33.0 33.0 33.0 33.0\nTmin(C) 24.0 24.0 24.0 24.0 24.0\nRH-I(%) 80 80 80 80 80\n")
    a, b = parse(old), parse(new)
    assert issued_from("x.pdf", old) == dt.date(2025, 9, 30) and a.rain.tolist() == [0.2, 0.1, 0.2, 0.1, 0.1]
    assert a.date.iloc[0] == dt.date(2025, 10, 1) and a.tmax.tolist() == [31] * 5 and a.tmin.tolist() == [24] * 5
    assert issued_from("x.pdf", new) == dt.date(2025, 11, 14) and b.date.iloc[-1] == dt.date(2025, 11, 19)
    assert b.rain.tolist() == [0.2, 0.1, 1.0, 0.1, 0.1] and b.tmax.tolist() == [33.0] * 5 and b.tmin.tolist() == [24.0] * 5


def main(start="2024-03-01", parse_only=False):
    from pypdf import PdfReader
    self_check()
    folder = RAW / "kau"
    folder.mkdir(parents=True, exist_ok=True)
    seen = {}
    day, end = dt.date.fromisoformat(start), dt.date.today()
    if parse_only:  # re-read the PDFs already downloaded
        seen = {f.name: d for f in folder.glob("*.pdf") for d, pre in DISTRICTS.items() if f.name.lower().startswith(pre)}
        day = end + dt.timedelta(days=1)
    while day <= end:  # the index lists the last several days' bulletins, so every 3rd day covers them all
        try:
            for district, u in pdf_links(day):
                seen[u] = district
        except requests.RequestException as e:
            print("index", day, e)
        day += dt.timedelta(days=3)
        time.sleep(0.5)
    print(f"{len(seen)} bulletin PDFs {'cached' if parse_only else 'listed'}")
    if not parse_only:  # the table is rebuilt from every PDF on disk, so a short crawl window loses nothing
        seen.update({f.name: d for f in folder.glob("*.pdf") for d, pre in DISTRICTS.items()
                     if f.name.lower().startswith(pre) and not any(u.endswith("/" + f.name) for u in seen)})

    rows, failed = [], []
    for u, district in sorted(seen.items()):
        f = folder / u.rsplit("/", 1)[-1]
        if not f.exists():
            try:
                r = requests.get(u, headers=HEAD, timeout=60)
                r.raise_for_status()
                f.write_bytes(r.content)
                time.sleep(0.3)
            except requests.RequestException as e:
                failed.append((u, str(e)[:60]))
                continue
        try:
            text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(f.read_bytes())).pages)
        except Exception as e:
            failed.append((u, f"unreadable: {e}"[:60]))
            continue
        table = parse(text)
        issued = issued_from(u, text)
        if table is None or issued is None:
            failed.append((u, "no forecast table"))
            continue
        table["lead"] = [(d - issued).days for d in table.date]
        rows.append(table.assign(location=district, issued=issued, source=u))
    df = pd.concat(rows, ignore_index=True)
    df = df[df.lead.between(1, 7)].drop_duplicates(["location", "issued", "date"])
    df.to_csv(OUT, index=False)
    print(f"{len(df)} forecast days from {df.issued.nunique()} bulletins "
          f"({df.groupby('location').issued.nunique().to_dict()}), {df.issued.min()} .. {df.issued.max()}; "
          f"{len(failed)} bulletins without a readable table")
    for u, why in failed[:10]:
        print("  skipped", u.rsplit("/", 1)[-1], why)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-03-01")
    ap.add_argument("--parse-only", action="store_true", help="parse the cached PDFs without crawling")
    a = ap.parse_args()
    main(a.start, a.parse_only)
