"""Download lead-time NWP forecasts, ERA5, NASA POWER, IMD station and IMD gridded rain into research/data/raw/.

Usage: python -m research.fetch [--end YYYY-MM-DD]
Incremental: each per-location file is extended at both ends to cover FORECAST_START (or 1991 for ERA5) .. --end, so a
daily run only downloads the new days. Delete a file to force a full re-download.
"""
import argparse
import datetime as dt
import os
import time

import pandas as pd
import requests

from .config import CLIM_YEARS, FORECAST_START, LEADS, NWP_MODELS, RAW, STATIONS, TZ, locations

PREV_RUNS = "https://previous-runs-api.open-meteo.com/v1/forecast"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"
IMD_RAIN = "https://imdpune.gov.in/cmpg/Griddata/rainfall.php"  # IMD 0.25 deg gauge-based gridded daily rainfall
ISD = "https://noaa-global-hourly-pds.s3.amazonaws.com/{year}/{station}.csv"  # NOAA ISD global-hourly (SYNOP)
OGIMET = "https://www.ogimet.com/cgi-bin/getsynop"  # raw SYNOP reports from the WMO GTS, to the present day
OGIMET_START = "2025-01-01"


def _get(url, params, tries=6):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=180)
        except (requests.ConnectionError, requests.Timeout):
            if i == tries - 1:
                raise
            time.sleep(20 * (i + 1))
            continue
        if r.status_code == 200:
            time.sleep(1)  # stay well under Open-Meteo's per-minute limit
            try:
                return r.json()
            except ValueError:  # an empty or cut-off body under load: retry like a timeout
                if i == tries - 1:
                    raise
                time.sleep(20 * (i + 1))
                continue
        time.sleep(20 * (i + 1))  # 429s clear after a minute
    r.raise_for_status()


def _missing_ranges(f, start, end, keys):
    """Date ranges not yet in file f (before its first and after its last date), plus the existing rows."""
    if not f.exists():
        return [(start, end)], None
    old = pd.read_csv(f, parse_dates=["date"])
    first, last = old.date.min().date(), old.date.max().date()
    s, e = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    ranges = []
    if s < first:
        ranges.append((s.isoformat(), (first - dt.timedelta(days=1)).isoformat()))
    if last < e:
        ranges.append(((last + dt.timedelta(days=1)).isoformat(), e.isoformat()))
    return ranges, old


def _save(f, old, new, keys):
    df = pd.concat([x for x in (old, new) if x is not None and len(x)], ignore_index=True)
    df["date"] = pd.to_datetime(df.date)
    tmp = f.with_name(f.name + ".tmp")  # write then swap: a run killed mid-write never leaves half a file
    df.drop_duplicates(keys, keep="last").sort_values(keys).to_csv(tmp, index=False)
    os.replace(tmp, f)
    return len(new) if new is not None else 0


def _daily_from_hourly(h: pd.DataFrame, temp_col: str, rain_col: str) -> pd.DataFrame:
    g = h.groupby(h["time"].dt.date)
    out = pd.DataFrame({"tmax": g[temp_col].max(), "tmin": g[temp_col].min(), "precip": g[rain_col].sum(min_count=24)})
    # a day counts only if all 24 hourly values exist
    full = g[temp_col].count() == 24
    out.loc[~full, ["tmax", "tmin"]] = float("nan")
    out.index = pd.to_datetime(out.index)
    return out


def fetch_forecasts(loc, end):
    f = RAW / f"fc_{loc.location}.csv"
    ranges, old = _missing_ranges(f, FORECAST_START, end, ["date", "model", "lead"])
    chunks = []  # a new location needs ~32 months; the previous-runs API times out on requests that long
    for s, e in ranges:
        s, e = dt.date.fromisoformat(s), dt.date.fromisoformat(e)
        while s <= e:
            chunks.append((s.isoformat(), min(e, s + dt.timedelta(days=179)).isoformat()))
            s += dt.timedelta(days=180)
    frames = []
    for s, e in chunks:
        for model in NWP_MODELS:
            hourly = [f"{v}_previous_day{n}" for n in LEADS for v in ("temperature_2m", "precipitation")]
            j = _get(PREV_RUNS, dict(latitude=loc.latitude, longitude=loc.longitude, hourly=",".join(hourly),
                                     start_date=s, end_date=e, models=model, timezone=TZ))
            h = pd.DataFrame(j["hourly"])
            h["time"] = pd.to_datetime(h["time"])
            for n in LEADS:
                d = _daily_from_hourly(h, f"temperature_2m_previous_day{n}", f"precipitation_previous_day{n}")
                d["model"], d["lead"] = model, n
                frames.append(d.rename_axis("date").reset_index())
    new = pd.concat(frames).assign(location=loc.location) if frames else None
    return _save(f, old, new, ["date", "model", "lead"]) if new is not None else 0


def rain_0830(h, col):
    """24 h rain from 08:30 IST (03 UTC) on day D to 08:30 IST on D+1, labelled D: the window of IMD gauges, IMD
    gridded rain and IMD's district forecasts. h["time"] is UTC; each hourly value is the rain of the hour ending
    then, so the window is the 24 values stamped 04 UTC on D .. 03 UTC on D+1. Days without all 24 hours are dropped."""
    t = pd.to_datetime(h["time"])
    day = (t - pd.Timedelta(hours=4)).dt.normalize()  # 04 UTC D .. 03 UTC D+1 -> D
    g = h[col].groupby(day)
    return g.sum(min_count=24).where(g.count() == 24)


def fetch_rain0830(loc, end):
    """Lead-time NWP rain on the IMD 08:30-08:30 window (research/data/raw/fc0830_<location>.csv).
    The last 4 hours of a window (03:30-08:30 IST next morning) come from the previous_dayN value of the next UTC day,
    i.e. a run up to 24 h newer than the rest; live forecasts use a single run, so the archive is slightly optimistic
    for those hours."""
    f = RAW / f"fc0830_{loc.location}.csv"
    ranges, old = _missing_ranges(f, FORECAST_START, end, ["date", "model", "lead"])
    frames = []
    for s, e in ranges:
        s, e = dt.date.fromisoformat(s), dt.date.fromisoformat(e)
        while s <= e:
            ce = min(e, s + dt.timedelta(days=179))
            for model in NWP_MODELS:
                j = _get(PREV_RUNS, dict(latitude=loc.latitude, longitude=loc.longitude, models=model, timezone="GMT",
                                         hourly=",".join(f"precipitation_previous_day{n}" for n in LEADS),
                                         start_date=s.isoformat(), end_date=(ce + dt.timedelta(days=1)).isoformat()))
                h = pd.DataFrame(j["hourly"])
                for n in LEADS:
                    r = rain_0830(h, f"precipitation_previous_day{n}")
                    r = r[(r.index >= pd.Timestamp(s)) & (r.index <= pd.Timestamp(ce))].dropna()
                    frames.append(pd.DataFrame({"date": r.index, "model": model, "lead": n, "precip0830": r.values}))
            s = ce + dt.timedelta(days=1)
    new = pd.concat(frames).assign(location=loc.location) if frames else None
    return _save(f, old, new, ["date", "model", "lead"]) if new is not None else 0


def _check_rain0830():
    """Synthetic UTC hours: 1 mm in every hour -> 24 mm per window; the window starts at 04 UTC (rain of 03-04 UTC)."""
    t = pd.date_range("2025-07-01T00:00", "2025-07-03T23:00", freq="h")
    h = pd.DataFrame({"time": t.strftime("%Y-%m-%dT%H:%M"), "p": 1.0})
    h.loc[t == pd.Timestamp("2025-07-02T03:00"), "p"] = 10.0  # 02:00-03:00 UTC on 2 Jul = 07:30-08:30 IST -> window of 1 Jul
    r = rain_0830(h, "p")
    assert r[pd.Timestamp("2025-07-01")] == 33.0 and r[pd.Timestamp("2025-07-02")] == 24.0, r
    assert pd.isna(r.get(pd.Timestamp("2025-06-30"), float("nan")))  # 04-23 UTC on 30 Jun missing -> no value
    assert pd.Timestamp("2025-07-03") not in r.dropna().index       # needs 4 July 00-03 UTC


def fetch_era5(loc, end):
    f = RAW / f"era5_{loc.location}.csv"
    ranges, old = _missing_ranges(f, f"{CLIM_YEARS[0]}-01-01", end, ["date"])
    frames = []
    for s, e in ranges:
        j = _get(ARCHIVE, dict(latitude=loc.latitude, longitude=loc.longitude, start_date=s, end_date=e,
                               daily="temperature_2m_max,temperature_2m_min,precipitation_sum", models="era5",
                               timezone=TZ))
        d = pd.DataFrame(j["daily"]).rename(columns={"time": "date", "temperature_2m_max": "tmax",
                                                     "temperature_2m_min": "tmin", "precipitation_sum": "precip"})
        frames.append(d.dropna(subset=["tmax", "tmin", "precip"], how="all")
                      .assign(location=loc.location, elevation=j.get("elevation")))
    new = pd.concat(frames) if frames else None
    return _save(f, old, new, ["date"]) if new is not None else 0


def fetch_power(loc, end):
    f = RAW / f"power_{loc.location}.csv"
    ranges, old = _missing_ranges(f, FORECAST_START, end, ["date"])
    frames = []
    for s, e in ranges:
        j = _get(POWER, dict(parameters="T2M_MAX,T2M_MIN,PRECTOTCORR", community="AG", latitude=loc.latitude,
                             longitude=loc.longitude, start=s.replace("-", ""), end=e.replace("-", ""), format="JSON"))
        p = j["properties"]["parameter"]
        d = pd.DataFrame({"tmax": p["T2M_MAX"], "tmin": p["T2M_MIN"], "precip": p["PRECTOTCORR"]})
        d = d.replace(-999.0, float("nan"))
        d.index = pd.to_datetime(d.index, format="%Y%m%d")
        frames.append(d.dropna(how="all").rename_axis("date").reset_index().assign(location=loc.location))
    new = pd.concat(frames) if frames else None
    return _save(f, old, new, ["date"]) if new is not None else 0


def fetch_station(location, station, end):
    """NOAA ISD hourly SYNOP file per year; past years are cached, the current year is refreshed each run."""
    got = 0
    for year in range(int(FORECAST_START[:4]), dt.date.fromisoformat(end).year + 1):
        f = RAW / f"stn_{station}_{year}.csv"
        if f.exists() and year < dt.date.today().year:
            continue
        r = requests.get(ISD.format(year=year, station=station), timeout=120)
        if r.status_code == 404:  # no reports for that year (yet)
            continue
        r.raise_for_status()
        f.with_name(f.name + ".tmp").write_bytes(r.content)
        os.replace(f.with_name(f.name + ".tmp"), f)
        got += 1
    return got


HIST = RAW / "stn_hist"  # older station years, kept apart so they never enter the forecast-observation pairs


def fetch_station_history(station, first=1991, last=2023):
    """Earlier ISD years of a station (for a station climatology baseline); cached, missing years skipped."""
    HIST.mkdir(parents=True, exist_ok=True)
    got = 0
    for year in range(first, last + 1):
        f = HIST / f"stn_{station}_{year}.csv"
        if f.exists():
            continue
        r = requests.get(ISD.format(year=year, station=station), timeout=180)
        if r.status_code in (403, 404):
            continue
        r.raise_for_status()
        f.with_name(f.name + ".tmp").write_bytes(r.content)
        os.replace(f.with_name(f.name + ".tmp"), f)
        got += 1
    return got


def fetch_ogimet(station, today=None):
    """Raw SYNOP reports of an IMD station from Ogimet's GTS archive, month by month. NOAA ISD's India feed stops on
    2025-08-24; Ogimet continues to the present, so it supplies station truth for 2025-2026 and for live verification.
    Starts in 2025-01 to overlap ISD, so the two decodings can be cross-checked (dataset.check_ogimet_vs_isd)."""
    wmo = station[:5]
    f = RAW / f"ogimet_{wmo}.csv"
    old = pd.read_csv(f, dtype=str) if f.exists() else None
    today = today or dt.date.today()
    # late reports arrive for a few days, so the last week is fetched again
    s = dt.date.fromisoformat(OGIMET_START) if old is None else pd.to_datetime(old.time).max().date() - dt.timedelta(days=7)
    rows = []
    while s <= today:
        e = min((s.replace(day=1) + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1), today)
        r = requests.get(OGIMET, params={"block": wmo, "begin": f"{s:%Y%m%d}0000", "end": f"{e:%Y%m%d}2359"},
                         headers={"User-Agent": "CropCast research (MTech); monthly requests"}, timeout=120)
        r.raise_for_status()
        lines = [x for x in r.text.splitlines() if x.startswith(wmo + ",")]
        if not lines and r.text.strip() and not r.text.lstrip().startswith("#"):
            raise RuntimeError(f"Ogimet refused {s}..{e}: {r.text[:100]!r}")  # e.g. the per-IP quota
        for x in lines:
            p = x.split(",", 6)
            rows.append({"time": f"{p[1]}-{p[2]}-{p[3]}T{p[4]}:{p[5]}", "report": p[6]})
        s = e + dt.timedelta(days=1)
        time.sleep(20)  # Ogimet asks for light use
    new = pd.DataFrame(rows, columns=["time", "report"])
    df = pd.concat([x for x in (old, new) if x is not None], ignore_index=True)
    tmp = f.with_name(f.name + ".tmp")
    df.drop_duplicates("time", keep="last").sort_values("time").to_csv(tmp, index=False)
    os.replace(tmp, f)
    return len(new)


def fetch_imd(year):
    """IMD gridded rainfall for one year (float32, 365/366 x 129 x 135). IMD publishes a year after it ends."""
    f = RAW / f"imd_rf_{year}.grd"
    if f.exists():
        return 0
    r = requests.post(IMD_RAIN, data={"rain": str(year)}, timeout=900)
    r.raise_for_status()
    if len(r.content) < 1024:
        print(f"IMD rainfall {year} not published yet")
        return 0
    f.with_name(f.name + ".tmp").write_bytes(r.content)
    os.replace(f.with_name(f.name + ".tmp"), f)
    return 1


def main(end=None):
    end = end or (dt.date.today() - dt.timedelta(days=7)).isoformat()
    RAW.mkdir(parents=True, exist_ok=True)
    _check_rain0830()
    failures = []
    for loc in locations().itertuples():
        counts = {}
        for fn in (fetch_forecasts, fetch_rain0830, fetch_era5, fetch_power):
            try:
                counts[fn.__name__[6:]] = fn(loc, end)
            except Exception as e:  # keep going; a missing file is reported by dataset.py
                failures.append(f"{fn.__name__} {loc.location}: {e}")
        print("done", loc.location, "new rows:", counts, flush=True)
    for location, station in STATIONS.items():
        try:
            print("station", station, "files refreshed:", fetch_station(location, station, end))
        except Exception as e:
            failures.append(f"fetch_station {station}: {e}")
        try:
            print("station", station, "Ogimet reports:", fetch_ogimet(station))
        except Exception as e:
            failures.append(f"fetch_ogimet {station}: {e}")
    for year in range(int(FORECAST_START[:4]), dt.date.fromisoformat(end).year + 1):
        try:
            fetch_imd(year)
        except Exception as e:
            failures.append(f"fetch_imd {year}: {e}")
    for msg in failures:
        print("FAILED", msg)
    return failures


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", default=None)
    main(ap.parse_args().end)
