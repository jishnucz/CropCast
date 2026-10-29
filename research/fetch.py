"""Download lead-time NWP forecasts, ERA5 and NASA POWER for every location into research/data/raw/.

Usage: python -m research.fetch [--end YYYY-MM-DD]
Re-running skips files that already exist; delete a file to refresh it.
"""
import argparse
import datetime as dt
import time

import pandas as pd
import requests

from .config import CLIM_YEARS, FORECAST_START, LEADS, NWP_MODELS, RAW, TZ, locations

PREV_RUNS = "https://previous-runs-api.open-meteo.com/v1/forecast"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"
IMD_RAIN = "https://imdpune.gov.in/cmpg/Griddata/rainfall.php"  # IMD 0.25 deg gauge-based gridded daily rainfall


def _get(url, params, tries=4):
    for i in range(tries):
        r = requests.get(url, params=params, timeout=120)
        if r.status_code == 200:
            return r.json()
        time.sleep(5 * (i + 1))
    r.raise_for_status()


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
    if f.exists():
        return
    frames = []
    for model in NWP_MODELS:
        hourly = [f"{v}_previous_day{n}" for n in LEADS for v in ("temperature_2m", "precipitation")]
        j = _get(PREV_RUNS, dict(latitude=loc.latitude, longitude=loc.longitude, hourly=",".join(hourly),
                                 start_date=FORECAST_START, end_date=end, models=model, timezone=TZ))
        h = pd.DataFrame(j["hourly"])
        h["time"] = pd.to_datetime(h["time"])
        for n in LEADS:
            d = _daily_from_hourly(h, f"temperature_2m_previous_day{n}", f"precipitation_previous_day{n}")
            d["model"], d["lead"] = model, n
            frames.append(d.rename_axis("date").reset_index())
    pd.concat(frames).assign(location=loc.location).to_csv(f, index=False)


def fetch_era5(loc, end):
    f = RAW / f"era5_{loc.location}.csv"
    if f.exists():
        return
    j = _get(ARCHIVE, dict(latitude=loc.latitude, longitude=loc.longitude, start_date=f"{CLIM_YEARS[0]}-01-01",
                           end_date=end, daily="temperature_2m_max,temperature_2m_min,precipitation_sum",
                           models="era5", timezone=TZ))
    d = pd.DataFrame(j["daily"]).rename(columns={"time": "date", "temperature_2m_max": "tmax",
                                                 "temperature_2m_min": "tmin", "precipitation_sum": "precip"})
    d.assign(location=loc.location, elevation=j.get("elevation")).to_csv(f, index=False)


def fetch_power(loc, end):
    f = RAW / f"power_{loc.location}.csv"
    if f.exists():
        return
    j = _get(POWER, dict(parameters="T2M_MAX,T2M_MIN,PRECTOTCORR", community="AG", latitude=loc.latitude,
                         longitude=loc.longitude, start=FORECAST_START.replace("-", ""),
                         end=end.replace("-", ""), format="JSON"))
    p = j["properties"]["parameter"]
    d = pd.DataFrame({"tmax": p["T2M_MAX"], "tmin": p["T2M_MIN"], "precip": p["PRECTOTCORR"]})
    d = d.replace(-999.0, float("nan"))
    d.index = pd.to_datetime(d.index, format="%Y%m%d")
    d.rename_axis("date").reset_index().assign(location=loc.location).to_csv(f, index=False)


def fetch_imd(year):
    """IMD gridded rainfall for one year (float32, 365/366 x 129 x 135). IMD publishes a year after it ends."""
    f = RAW / f"imd_rf_{year}.grd"
    if f.exists():
        return
    r = requests.post(IMD_RAIN, data={"rain": str(year)}, timeout=900)
    r.raise_for_status()
    if len(r.content) < 1024:
        print(f"IMD rainfall {year} not published yet")
        return
    f.write_bytes(r.content)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", default=(dt.date.today() - dt.timedelta(days=7)).isoformat())
    a = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    for loc in locations().itertuples():
        for fn in (fetch_forecasts, fetch_era5, fetch_power):
            try:
                fn(loc, a.end)
            except Exception as e:  # keep going; a missing file is reported by dataset.py
                print(f"{fn.__name__} {loc.location}: {e}")
        print("done", loc.location, flush=True)
    for year in range(int(FORECAST_START[:4]), dt.date.fromisoformat(a.end).year + 1):
        try:
            fetch_imd(year)
        except Exception as e:
            print(f"fetch_imd {year}: {e}")


if __name__ == "__main__":
    main()
