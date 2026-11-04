"""Build the paired forecast/observation table and the ERA5 climatology.

Usage: python -m research.dataset
Writes research/data/pairs.csv.gz and research/data/climatology.csv.gz (both tracked).
"""
import os

import numpy as np
import pandas as pd

from .config import CLIM_YEARS, NWP_MODELS, PROCESSED, QUANTILES, RAW, STATIONS, VARS, locations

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


def _isd_temp(s: pd.Series, code: str) -> pd.Series:
    """ISD KA group '240,M,+0304,1' -> 30.4 for the given extreme code (M max, N min), else NaN."""
    p = s.str.split(",", expand=True).reindex(columns=range(4))  # an all-empty column splits into fewer fields
    ok = (p[0] == "240") & (p[1] == code) & (p[2] != "+9999") & p[3].isin(["0", "1", "4", "5", "9"])
    t = pd.to_numeric(p[2], errors="coerce") / 10
    return t.where(ok & t.between(5, 50))


def station_obs(station: str, folder=None) -> pd.DataFrame:
    """Daily Tmax/Tmin/24 h rain from an IMD synoptic station's FM-12 reports (NOAA ISD), on the ERA5 calendar day:
    - Tmax: 24 h maximum reported at 12 UTC (17:30 IST) -> same day; a 03 UTC repeat of it -> previous day (fallback)
    - Tmin: 24 h minimum reported at 03 UTC (08:30 IST) -> same day (the night's minimum)
    - rain: 24 h total to 08:30 IST reported at 03 UTC -> previous day (as for IMD gridded rain). SYNOP omits the
      group when there was no rain, so a 03 UTC report without it counts as 0 mm (on such days IMD gridded rain
      averaged 0.6 mm in 2025; 4% of them had >= 1 mm). Trace (condition 2) is 0 mm.
    """
    files = sorted((folder or RAW).glob(f"stn_{station}_*.csv"))
    if not files:
        return pd.DataFrame(columns=["date", "stn_tmax", "stn_tmin", "stn_precip"])
    d = pd.concat([pd.read_csv(f, low_memory=False, dtype=str) for f in files], ignore_index=True)
    d = d[d.REPORT_TYPE.str.strip() == "FM-12"].drop_duplicates("DATE")
    t = pd.to_datetime(d.DATE)
    day, hr = t.dt.normalize(), t.dt.hour
    ka = [c for c in ("KA1", "KA2", "KA3", "KA4") if c in d]
    tmax = pd.concat([_isd_temp(d[c].fillna(""), "M") for c in ka], axis=1).max(axis=1)
    tmin = pd.concat([_isd_temp(d[c].fillna(""), "N") for c in ka], axis=1).min(axis=1)
    mx = pd.concat([tmax[hr == 12].groupby(day[hr == 12]).max(),
                    tmax[hr == 3].groupby(day[hr == 3] - pd.Timedelta(days=1)).max()], axis=1)
    mx = mx.iloc[:, 0].fillna(mx.iloc[:, 1])
    mn = tmin[hr == 3].groupby(day[hr == 3]).min()

    rain = pd.Series(np.nan, index=d.index)
    for c in [c for c in ("AA1", "AA2", "AA3", "AA4") if c in d]:
        p = d[c].fillna("").str.split(",", expand=True).reindex(columns=range(4))
        ok = (p[0] == "24") & (p[1] != "9999") & (p[3] != "9") & p[1].notna()
        mm = (pd.to_numeric(p[1], errors="coerce") / 10).where(p[2] != "2", 0.0)
        rain = rain.fillna(mm.where(ok))
    has_any_aa = d[[c for c in ("AA1", "AA2", "AA3", "AA4") if c in d]].notna().any(axis=1)
    rain = rain.where(has_any_aa, 0.0)  # report present, precipitation group omitted -> no rain
    pr = rain[hr == 3].groupby(day[hr == 3] - pd.Timedelta(days=1)).max()

    out = pd.concat([mx.rename("stn_tmax"), mn.rename("stn_tmin"), pr.rename("stn_precip")], axis=1)
    return out.rename_axis("date").reset_index()


def self_check(tmp):
    """Synthetic FM-12 rows: max at 12 UTC, min at 03 UTC, 24 h rain shifted back a day, omitted group = 0 mm."""
    rows = [  # DATE, KA1, KA2, AA1
        ("2024-07-29T03:00:00", "240,M,+0304,1", "240,N,+0238,1", "24,0270,3,1"),
        ("2024-07-29T12:00:00", "240,M,+0270,1", "", "09,0310,3,1"),
        ("2024-07-30T03:00:00", "240,M,+0270,1", "240,N,+0230,1", "24,1630,3,1"),
        ("2024-07-31T03:00:00", "240,M,+9999,1", "240,N,+0237,1", ""),  # no rain group -> 0 mm on 07-30
        ("2024-08-01T03:00:00", "", "", "24,0000,2,1"),                 # trace -> 0 mm on 07-31
    ]
    pd.DataFrame(rows, columns=["DATE", "KA1", "KA2", "AA1"]).assign(REPORT_TYPE="FM-12").to_csv(
        tmp / "stn_TEST_2024.csv", index=False)
    global RAW
    saved, RAW = RAW, tmp
    try:
        o = station_obs("TEST").set_index("date")
    finally:
        RAW = saved
    assert o.loc["2024-07-29", "stn_tmax"] == 27.0 and o.loc["2024-07-28", "stn_tmax"] == 30.4  # 12 UTC wins
    assert o.loc["2024-07-29", "stn_tmin"] == 23.8 and o.loc["2024-07-30", "stn_tmin"] == 23.0
    assert o.loc["2024-07-28", "stn_precip"] == 27.0 and o.loc["2024-07-29", "stn_precip"] == 163.0
    assert o.loc["2024-07-30", "stn_precip"] == 0.0 and o.loc["2024-07-31", "stn_precip"] == 0.0
    assert np.isnan(o.loc["2024-07-30", "stn_tmax"])  # +9999 is missing
    (tmp / "stn_TEST_2024.csv").unlink()


def _synop(report):
    """One FM-12 SYNOP -> (tmax, tmin, rain24) from section 333 (1snTxTxTx, 2snTnTnTn, 7R24R24R24R24) and the
    precipitation indicator iR: 3 = no precipitation (0 mm), 4 = not observed. 6RRRt groups with tR=4 (24 h) are a
    fallback. Returns NaN for whatever the report does not contain."""
    nan = float("nan")
    tok = report.replace("=", " ").split()
    if "NIL" in tok or len(tok) < 5 or tok[0] != "AAXX":
        return nan, nan, nan
    ir = tok[3][0]
    k = 6 if tok[4][3:5] == "99" else 5  # ff >= 99 kt is followed by a 00fff group
    s3 = tok[tok.index("333") + 1:] if "333" in tok else []
    if "555" in s3:
        s3 = s3[:s3.index("555")]
    s1 = tok[k:tok.index("333")] if "333" in tok else tok[k:(tok.index("555") if "555" in tok else len(tok))]
    temp = lambda g: (-1 if g[1] == "1" else 1) * int(g[2:]) / 10 if g[1] in "01" and g[2:].isdigit() else nan
    tmax = tmin = nan
    for g in s3:  # groups come in ascending order; 1 and 2 precede everything else
        if g[0] == "1" and np.isnan(tmax):
            tmax = temp(g)
        elif g[0] == "2" and np.isnan(tmin):
            tmin = temp(g)
        elif g[0] not in "012":
            break

    def rrr(g):  # 6RRRt with tR=4 (24 h); IMD's 03 UTC reports send tR as "/" for the 24 h total (checked against ISD)
        if g[4] not in "4/" or not g[1:4].isdigit():
            return nan
        v = int(g[1:4])
        return 0.0 if v == 990 else (v - 990) / 10 if v > 990 else float(v)

    rain = nan
    if ir == "3":
        rain = 0.0
    elif ir in "012":
        r7 = [g for g in s3 if g[0] == "7" and g[1:].isdigit()]
        if r7:
            rain = 0.0 if r7[0][1:] == "9999" else int(r7[0][1:]) / 10
        else:
            sixes = [g for g in s1 if g[0] == "6"] + ([] if any(g.startswith("55") for g in s3) else [g for g in s3 if g[0] == "6"])
            rain = next((x for x in map(rrr, sixes) if not np.isnan(x)), nan)
    ok = lambda t: t if 5 <= t <= 50 else nan
    return ok(tmax), ok(tmin), rain if 0 <= rain < 600 else nan


def ogimet_obs(station: str) -> pd.DataFrame:
    """Daily values from Ogimet's raw SYNOP archive, on the same calendar conventions as station_obs (NOAA ISD)."""
    f = RAW / f"ogimet_{station[:5]}.csv"
    if not f.exists():
        return pd.DataFrame(columns=["date", "stn_tmax", "stn_tmin", "stn_precip"])
    d = pd.read_csv(f, dtype=str)
    t = pd.to_datetime(d.time)
    day, hr = t.dt.normalize(), t.dt.hour
    v = pd.DataFrame([_synop(r) for r in d.report], columns=["tmax", "tmin", "rain"], index=d.index)
    mx = pd.concat([v.tmax[hr == 12].groupby(day[hr == 12]).max(),
                    v.tmax[hr == 3].groupby(day[hr == 3] - pd.Timedelta(days=1)).max()], axis=1)
    mx = mx.iloc[:, 0].fillna(mx.iloc[:, 1])
    mn = v.tmin[hr == 3].groupby(day[hr == 3]).min()
    pr = v.rain[hr == 3].groupby(day[hr == 3] - pd.Timedelta(days=1)).max()
    out = pd.concat([mx.rename("stn_tmax"), mn.rename("stn_tmin"), pr.rename("stn_precip")], axis=1)
    return out.rename_axis("date").reset_index()


def synop_check():
    """Hand-decoded Palakkad reports (Ogimet, Oct 2026) and edge cases."""
    r03 = "AAXX 29034 43335 31896 49901 10256 20223 40097 71022 84030 333 10331 20228 58010 555 10328="
    r12 = "AAXX 28124 43335 32597 50902 10306 20240 40060 83530 333 10331 59012="
    assert _synop(r03)[:2] == (33.1, 22.8) and _synop(r03)[2] == 0.0  # iR=3: no rain
    assert _synop(r12)[0] == 33.1 and np.isnan(_synop(r12)[1])
    assert _synop("AAXX 01034 43335 11896 49901 10256 20223 60124 333 10331 20228 70452=")[2] == 45.2  # R24 group wins
    assert _synop("AAXX 01034 43335 11896 49901 10256 60124 333 20228=")[2] == 12.0                     # 6RRRt, tR=4
    assert _synop("AAXX 01034 43335 11896 49901 10256 69944 333 20228=")[2] == 0.4                     # 994 = 0.4 mm
    assert np.isnan(_synop("AAXX 01034 43335 41896 49901 10256 333 20228=")[2])                         # iR=4
    assert _synop("AAXX 20034 43335 22597 61404 10256 20223 40114 84530 333 10301 20240 59001 6998/ 555 00008 10010=")[2] == 0.8
    assert _synop("AAXX 13034 43335 22897 61407 10256 333 10336 20240 59002 6051/ 555 10002=")[2] == 51.0
    assert np.isnan(_synop("AAXX 28004 43335 NIL=")[0])


def check_ogimet_vs_isd():
    """Where NOAA ISD and Ogimet overlap, how often the two decodings agree (same SYNOP messages, two archives)."""
    out = {}
    for loc, st in STATIONS.items():
        a, b = station_obs(st).set_index("date"), ogimet_obs(st).set_index("date")
        j = a.join(b, how="inner", lsuffix="_isd", rsuffix="_ogimet")
        out[loc] = {}
        for v, tol in (("tmax", 0.15), ("tmin", 0.15), ("precip", 0.5)):
            x = j[[f"stn_{v}_isd", f"stn_{v}_ogimet"]].dropna()
            out[loc][v] = {"n": int(len(x)), "agree": float(((x.iloc[:, 0] - x.iloc[:, 1]).abs() <= tol).mean()) if len(x) else None}
    return out


def stations() -> pd.DataFrame:
    """NOAA ISD where it exists, Ogimet SYNOP for the days ISD lacks (ISD's India feed stops on 2025-08-24)."""
    frames = []
    for loc, st in STATIONS.items():
        isd, og = station_obs(st).set_index("date"), ogimet_obs(st).set_index("date")
        frames.append(isd.combine_first(og).rename_axis("date").reset_index().assign(location=loc))
    return pd.concat(frames) if frames else pd.DataFrame(columns=["location", "date"])


def _write(df, path):
    """Write to a temp file and swap it in, so a reader (evaluate, a running experiment) never sees half a file."""
    tmp = path.with_name(path.name + ".tmp.gz")
    df.to_csv(tmp, index=False, float_format="%.3f")
    os.replace(tmp, path)


def main():
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        self_check(Path(tmp))
    synop_check()
    import json
    from .config import RESULTS
    agree = check_ogimet_vs_isd()
    print("Ogimet vs NOAA ISD agreement:", agree)
    RESULTS.mkdir(exist_ok=True)
    json.dump(agree, open(RESULTS / "station_sources.json", "w"), indent=1)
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
    _write(clim, PROCESSED / "climatology.csv.gz")

    fc["model"] = fc.model.map(SHORT)
    wide = fc.pivot_table(index=["location", "date", "lead"], columns="model", values=VARS)
    wide.columns = [f"{v}_{m}" for v, m in wide.columns]
    wide = wide.reset_index()
    # NWP rain on the IMD 08:30-08:30 window (fetch.fetch_rain0830), for training on and verifying against gauges
    f8 = [pd.read_csv(f, parse_dates=["date"]) for f in sorted(RAW.glob("fc0830_*.csv"))]
    if f8:
        r8 = pd.concat(f8)
        r8["model"] = r8.model.map(SHORT)
        r8 = r8.pivot_table(index=["location", "date", "lead"], columns="model", values="precip0830")
        r8.columns = [f"precip0830_{m}" for m in r8.columns]
        wide = wide.merge(r8.reset_index(), on=["location", "date", "lead"], how="left")

    obs = era5.rename(columns={v: f"obs_{v}" for v in VARS})[["location", "date", *[f"obs_{v}" for v in VARS]]]
    pw = power.rename(columns={v: f"power_{v}" for v in VARS})[["location", "date", *[f"power_{v}" for v in VARS]]]
    elev = era5.groupby("location").elevation.first().rename("elevation_m")

    df = (wide.merge(obs, on=["location", "date"]).merge(pw, on=["location", "date"], how="left")
          .merge(locs[["location", "latitude", "longitude"]], on="location").join(elev, on="location")
          .merge(imd_rain(locs), on=["location", "date"], how="left")
          .merge(stations(), on=["location", "date"], how="left"))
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
    _write(df, PROCESSED / "pairs.csv.gz")


if __name__ == "__main__":
    main()
