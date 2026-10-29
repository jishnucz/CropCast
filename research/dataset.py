"""Build the paired forecast/observation table and the ERA5 climatology.

Usage: python -m research.dataset
Writes research/data/pairs.csv.gz and research/data/climatology.csv.gz (both tracked).
"""
import numpy as np
import pandas as pd

from .config import CLIM_YEARS, NWP_MODELS, PROCESSED, QUANTILES, RAW, VARS, locations

SHORT = {"gfs_seamless": "gfs", "ecmwf_ifs025": "ecmwf", "icon_seamless": "icon"}


def climatology(era5: pd.DataFrame) -> pd.DataFrame:
    """Per location and day-of-year: mean and quantiles of each variable over a +-7 day window, 1991-2020."""
    e = era5[(era5.date.dt.year >= CLIM_YEARS[0]) & (era5.date.dt.year <= CLIM_YEARS[1])].copy()
    e["doy"] = e.date.dt.dayofyear.clip(upper=365)
    rows = []
    for loc, g in e.groupby("location"):
        for doy in range(1, 366):
            dist = np.abs(((g.doy - doy + 182) % 365) - 182)
            w = g[dist <= 7]
            row = {"location": loc, "doy": doy}
            for v in VARS:
                row[f"clim_mean_{v}"] = w[v].mean()
                for q, val in zip(QUANTILES, np.quantile(w[v], QUANTILES)):
                    row[f"clim_q{q:.2f}_{v}"] = val
            rows.append(row)
    return pd.DataFrame(rows)


def imd_rain(locs: pd.DataFrame) -> pd.DataFrame:
    """IMD gridded rainfall at each location's 0.25 deg cell. IMD's day D is the 24 h ending 08:30 IST on D, so it is
    assigned to calendar day D-1 (this alignment maximises agreement with ERA5 and every NWP model)."""
    frames = []
    for f in sorted(RAW.glob("imd_rf_*.grd")):
        year = int(f.stem[-4:])
        a = np.fromfile(f, "<f4")
        a = a.reshape(len(a) // (129 * 135), 129, 135)
        a[a < -900] = np.nan
        dates = pd.date_range(f"{year}-01-01", periods=len(a)) - pd.Timedelta(days=1)
        for r in locs.itertuples():
            i, j = round((r.latitude - 6.5) / 0.25), round((r.longitude - 66.5) / 0.25)
            frames.append(pd.DataFrame({"location": r.location, "date": dates, "imd_precip": a[:, i, j]}))
    return pd.concat(frames) if frames else pd.DataFrame(columns=["location", "date", "imd_precip"])


def main():
    locs = locations()
    fc, era5, power = [], [], []
    for loc in locs.location:
        for name, bucket in (("fc", fc), ("era5", era5), ("power", power)):
            f = RAW / f"{name}_{loc}.csv"
            if f.exists():
                bucket.append(pd.read_csv(f, parse_dates=["date"]))
            else:
                print("missing", f.name)
    fc, era5, power = (pd.concat(x) for x in (fc, era5, power))

    clim = climatology(era5)
    clim.to_csv(PROCESSED / "climatology.csv.gz", index=False, float_format="%.3f")

    fc["model"] = fc.model.map(SHORT)
    wide = fc.pivot_table(index=["location", "date", "lead"], columns="model", values=VARS)
    wide.columns = [f"{v}_{m}" for v, m in wide.columns]
    wide = wide.reset_index()

    obs = era5.rename(columns={v: f"obs_{v}" for v in VARS})[["location", "date", *[f"obs_{v}" for v in VARS]]]
    pw = power.rename(columns={v: f"power_{v}" for v in VARS})[["location", "date", *[f"power_{v}" for v in VARS]]]
    elev = era5.groupby("location").elevation.first().rename("elevation_m")

    df = (wide.merge(obs, on=["location", "date"]).merge(pw, on=["location", "date"], how="left")
          .merge(locs[["location", "latitude", "longitude"]], on="location").join(elev, on="location")
          .merge(imd_rain(locs), on=["location", "date"], how="left"))
    df["doy"] = df.date.dt.dayofyear.clip(upper=365)
    df = df.merge(clim[["location", "doy", *[f"clim_mean_{v}" for v in VARS]]], on=["location", "doy"])

    # common sample: every model and the ERA5 observation present for that variable
    need = [f"{v}_{SHORT[m]}" for v in VARS for m in NWP_MODELS] + [f"obs_{v}" for v in VARS]
    before = len(df)
    df = df.dropna(subset=need).sort_values(["location", "date", "lead"])

    # drop locations whose ERA5 and GFS grid cells are both shared with an earlier location; compared on rain,
    # because Open-Meteo adjusts temperature for each point's elevation even inside one grid cell
    l1 = df[df.lead == 1]
    wide_o, wide_g = (l1.pivot(index="date", columns="location", values=c) for c in ("obs_precip", "precip_gfs"))
    dupes = []
    for i, a in enumerate(wide_o.columns):
        for b in wide_o.columns[i + 1:]:
            if b not in dupes and (wide_o[a] - wide_o[b]).abs().max() < 1e-6 and (wide_g[a] - wide_g[b]).abs().max() < 1e-6:
                dupes.append(b)
    if dupes:
        print("dropping grid-cell duplicates:", dupes)
        df = df[~df.location.isin(dupes)]
    print(f"pairs: {len(df)} rows ({before} before dropping missing values and duplicates), "
          f"{df.location.nunique()} locations, {df.date.min().date()} -> {df.date.max().date()}")
    df.to_csv(PROCESSED / "pairs.csv.gz", index=False, float_format="%.3f")


if __name__ == "__main__":
    main()
