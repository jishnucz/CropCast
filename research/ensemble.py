"""Ensemble members: a daily archive of the ECMWF (51 members) and GFS (31 members) ensemble forecasts at every location,
from the Open-Meteo Ensemble API, and an EMOS that uses the ensembles' own spread.

The Ensemble API keeps no archive by lead time (it serves about the last three months as one stitched series), so this
collects one forward in time; past ensembles at every lead time exist in ECMWF's TIGGE archive, which needs an account
and bulk downloads. research.update calls archive_today() at 07:00 IST, when the served forecast is issued, so the
archive holds what an issue at that hour could use. Each raw response goes to the raw
archive (kind 'ensemble'); the members' mean and spread per location, variable, valid day and lead go to
archive/ensemble/features.csv (gitignored with archive/).

    python -m research.ensemble status       days archived, and whether training can start
    python -m research.ensemble archive      fetch today's ensembles now (research.update does this every morning)
    python -m research.ensemble train        once MIN_DAYS are archived: EnsembleEMOS against EMOS, at the stations
    python -m research.ensemble self-check

Until a trained EnsembleEMOS verifies better and passes the promotion gate (research.registry), the served forecast is
unchanged.
"""
import csv
import datetime as dt
import json
import sys

import numpy as np
import pandas as pd
import requests

from . import archive_raw
from .emos import EMOS
from .verify import windows as W

API = "https://ensemble-api.open-meteo.com/v1/ensemble"
MODELS = {"ecmwf_ifs025": "ecmwf_ifs025_ensemble", "gfs025": "ncep_gefs025"}  # request name -> suffix of the response keys
WINDOWS = {"tmax": ("temperature_2m", "TMAX_ISTDAY"), "tmin": ("temperature_2m", "TMIN_ISTDAY"),
           "precip": ("precipitation", "RAIN_0830")}  # the served product's windows
DIR = archive_raw.ROOT.parent / "ensemble"
FEATURES = DIR / "features.csv"
COLUMNS = ["issue_date", "location", "model", "variable", "window", "label_date", "lead_day", "n_members", "mean", "sd",
           "sqrt_mean", "sqrt_sd", "fetched_utc"]  # fetched_utc: a fetch long after 07:00 IST sees later model runs
MIN_DAYS = 180  # about one dry season and one monsoon of issues before a first fit
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def features(j, issue, location, fetched=""):
    """Rows of COLUMNS from one Ensemble API response: per model, variable and valid day, the members' mean and spread
    (rain also on the square-root scale, the scale EMOS models rain on). Days with a fifth of the members missing are
    dropped."""
    h = j["hourly"]
    times = W.to_utc(h["time"], j.get("utc_offset_seconds"))
    rows = []
    for model, suffix in MODELS.items():
        for v, (var, window) in WINDOWS.items():
            members = [k for k in h if k.startswith(var) and k.endswith(suffix)]
            vals = {}
            for k in members:
                for _, _, d, _, _, x, _ in W.derive(times, {var: h[k]}, (window,)):
                    vals.setdefault(d, []).append(x)
            for d, xs in sorted(vals.items()):
                lead = (d - issue).days
                if lead < 1 or len(xs) < 0.8 * len(members) or len(xs) < 2:
                    continue
                a = np.array(xs, float)
                r = np.sqrt(np.clip(a, 0, None)) if v == "precip" else None
                rows.append([issue.isoformat(), location, model, v, window, d.isoformat(), lead, len(a), round(a.mean(), 3),
                             round(a.std(ddof=1), 3), round(r.mean(), 4) if r is not None else "",
                             round(r.std(ddof=1), 4) if r is not None else "", fetched])
    return rows


def archive_today(locs=None, now=None, get=requests.get, save=archive_raw.save, path=None):
    """Fetch and store today's ensembles for every location not yet archived today. Returns a short summary."""
    path = path or FEATURES
    issue = (now or dt.datetime.now(IST)).date()
    have = set()
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            have = {(r["issue_date"], r["location"]) for r in csv.DictReader(f)}
    new, failed = [], []
    for loc, lat, lon in (locs or archive_raw.locations()):
        if (issue.isoformat(), loc) in have:
            continue
        params = {"latitude": lat, "longitude": lon, "hourly": "temperature_2m,precipitation", "models": ",".join(MODELS),
                  "forecast_days": 8, "timezone": "GMT"}
        try:
            r = get(API, params=params, timeout=120)
        except requests.RequestException as e:
            failed.append(f"{loc}: {type(e).__name__}")
            continue
        okay = r.status_code == 200
        save("ensemble", API, params, r if okay else None, None if okay else f"HTTP {r.status_code}", location=loc,
             issue_date=issue.isoformat())
        if not okay:
            failed.append(f"{loc}: HTTP {r.status_code}")
            continue
        new += features(r.json(), issue, loc, dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"))
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        first = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if first:
                w.writerow(COLUMNS)
            w.writerows(new)
    return {"issue_date": issue.isoformat(), "rows": len(new), "failed": failed}


def status(path=None):
    path = path or FEATURES
    if not path.exists():
        return {"days": 0, "min_days": MIN_DAYS, "ready": False}
    issues = sorted(pd.read_csv(path, usecols=["issue_date"]).issue_date.unique())
    return {"days": len(issues), "first": issues[0], "last": issues[-1], "min_days": MIN_DAYS, "ready": len(issues) >= MIN_DAYS}


def training_frame(pairs, feats):
    """The pairs table with ens_mean_<model>_<v>, ens_sd_<model>_<v> (and ens_sqrt_* for rain) joined on location,
    valid date and lead. Rows without ensemble features are dropped."""
    f = feats.copy()
    f["date"] = pd.to_datetime(f.label_date)
    wide = f.pivot_table(index=["location", "date", "lead_day"], columns=["model", "variable"],
                         values=["mean", "sd", "sqrt_mean", "sqrt_sd"], aggfunc="last")
    wide.columns = [f"ens_{stat}_{m}_{v}" for stat, m, v in wide.columns]
    wide = wide.reset_index().rename(columns={"lead_day": "lead"})
    return pairs.merge(wide, on=["location", "date", "lead"], how="inner")


class EnsembleEMOS(EMOS):
    """EMOS with the ensembles: the mean adds each ensemble's mean to the three models and climatology, and the variance
    uses the ensembles' own spread instead of the spread of three models."""

    def _X(self, g):
        X, _ = super()._X(g)
        if self.v == "precip":
            means = [g[f"ens_sqrt_mean_{m}_{self.v}"].values for m in MODELS]
            sds = np.column_stack([g[f"ens_sqrt_sd_{m}_{self.v}"].values for m in MODELS])
        else:
            means = [g[f"ens_mean_{m}_{self.v}"].values for m in MODELS]
            sds = np.column_stack([g[f"ens_sd_{m}_{self.v}"].values for m in MODELS])
        return np.column_stack([X] + means), np.sqrt((sds.astype(float) ** 2).mean(axis=1))


def train():
    """EnsembleEMOS against EMOS on identical rows (days with ensembles and ERA5): both fitted as the served
    temperature EMOS is (research.evaluate.fit_frame, blocked cross-validation), scored at the IMD stations with the
    Gaussian CRPS before the station map, which would apply to both. Temperature only: rain is trained on IMD gridded
    rain, which reaches the archived days months later. Writes research/results/runs/ensemble_emos.json; promotion
    stays with research.registry."""
    from . import metrics as M
    from .config import PAIRS, RESULTS
    from .emos import _crps_gauss
    from .evaluate import fit_frame, folds
    from .served import station_rows
    s = status()
    if not s["ready"]:
        print(f"Not enough ensemble archive yet: {s['days']} of {MIN_DAYS} days. The served forecast is unchanged.")
        return None
    df = training_frame(pd.read_csv(PAIRS, parse_dates=["date"]), pd.read_csv(FEATURES))
    out = {"archive": s, "variables": {}}
    for v in ("tmax", "tmin"):
        d = df.dropna(subset=[f"ens_{st}_{m}_{v}" for st in ("mean", "sd") for m in MODELS]).reset_index(drop=True)
        if d.date.nunique() < MIN_DAYS:  # ERA5 arrives about five days late
            print(f"{v}: {d.date.nunique()} days with both ensembles and ERA5, fewer than {MIN_DAYS}; not trained yet")
            continue
        rows = station_rows(d, v)
        y, crps = rows[f"stn_{v}"].values, {}
        for name, cls in (("emos", EMOS), ("ensemble_emos", EnsembleEMOS)):
            c = np.full(len(rows), np.nan)
            for _, tr, te in folds(d.date):
                test = rows.index.isin(d.index[te])
                if test.any():
                    mu, sd = cls(v).fit(fit_frame(d[tr], v)).params(rows[test])
                    c[test] = _crps_gauss(y[test], mu, sd)
            crps[name] = c
        k = ~np.isnan(crps["emos"]) & ~np.isnan(crps["ensemble_emos"])
        diff = pd.Series(crps["ensemble_emos"][k] - crps["emos"][k]).groupby(rows.date.values[k]).mean()
        lo, hi = M.block_bootstrap_ci(diff.values)
        out["variables"][v] = {"n_days": int(len(diff)), "emos": float(crps["emos"][k].mean()),
                               "ensemble_emos": float(crps["ensemble_emos"][k].mean()), "mean_diff": float(diff.mean()),
                               "ci95": [float(lo), float(hi)], "dm_p": float(M.diebold_mariano(diff.values)[1])}
    f = RESULTS / "runs" / "ensemble_emos.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["variables"], indent=1))
    return out


def self_check():
    import tempfile
    from pathlib import Path
    # features: three members with known values give the right mean and spread, and only complete windows
    t0 = dt.datetime(2026, 11, 5, 0, tzinfo=dt.timezone.utc)
    times = [(t0 + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(8 * 24)]
    hourly = {"time": times}
    for i, suffix in enumerate(("ecmwf_ifs025_ensemble", "member01_ecmwf_ifs025_ensemble", "member02_ecmwf_ifs025_ensemble")):
        hourly[f"temperature_2m_{suffix}"] = [30.0 + i] * len(times)
        hourly[f"precipitation_{suffix}"] = [float(i)] * len(times)
    rows = features({"hourly": hourly, "utc_offset_seconds": 0}, dt.date(2026, 11, 5), "Palakkad")
    tmax = [r for r in rows if r[3] == "tmax" and r[6] == 1]
    assert tmax and tmax[0][8] == 31.0 and abs(tmax[0][9] - 1.0) < 1e-9, tmax[:1]   # members 30, 31, 32
    rain = [r for r in rows if r[3] == "precip" and r[6] == 1][0]
    assert rain[8] == 24.0 and rain[7] == 3, rain                                   # 0, 1, 2 mm/h over 24 h: mean 24
    assert not [r for r in rows if r[2] == "gfs025"]                                # no GFS members in this response
    assert max(r[6] for r in rows) <= 7
    # archive_today: one fetch per location and day, then nothing more that day
    calls = []

    def fake_get(url, params, timeout):
        calls.append(params["latitude"])
        return type("R", (), {"status_code": 200, "json": lambda self: {"hourly": hourly, "utc_offset_seconds": 0}, "content": b"{}"})()
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "features.csv"
        locs = [("Palakkad", 10.775, 76.651)]
        now = dt.datetime(2026, 11, 5, 7, tzinfo=IST)
        s1 = archive_today(locs, now, fake_get, lambda *a, **k: None, p)
        s2 = archive_today(locs, now, fake_get, lambda *a, **k: None, p)
        assert s1["rows"] > 0 and s2["rows"] == 0 and len(calls) == 1, (s1, s2, calls)
        assert status(p)["days"] == 1 and not status(p)["ready"]
        # the join to the pairs table
        pairs = pd.DataFrame({"location": ["Palakkad"], "date": [pd.Timestamp("2026-11-06")], "lead": [1], "obs_tmax": [31.0]})
        tf = training_frame(pairs, pd.read_csv(p))
        assert len(tf) == 1 and tf["ens_mean_ecmwf_ifs025_tmax"].iloc[0] == 31.0, tf.columns.tolist()
    # EnsembleEMOS uses the ensemble spread: with spread that tracks the error, it beats the three-model EMOS
    rng = np.random.default_rng(0)
    n = 6000
    truth = rng.normal(30, 2, n)
    sd_true = rng.uniform(0.3, 3.0, n)
    obs = truth + sd_true * rng.standard_normal(n)
    d = pd.DataFrame({"lead": 1, "clim_mean_tmax": 30.0, "obs_tmax": obs})
    for s in ("gfs", "ecmwf", "icon"):
        d[f"tmax_{s}"] = truth + rng.normal(0, 0.5, n)
    for m in MODELS:
        d[f"ens_mean_{m}_tmax"], d[f"ens_sd_{m}_tmax"] = truth, sd_true
    tr, te = d.iloc[:4000], d.iloc[4000:]
    from .emos import _crps_gauss
    c = {}
    for name, cls in (("emos", EMOS), ("ensemble", EnsembleEMOS)):
        mu, sd = cls("tmax").fit(tr).params(te)
        c[name] = _crps_gauss(te.obs_tmax.values, mu, sd).mean()
    assert c["ensemble"] < c["emos"] - 0.05, c
    print(f"ensemble self-check passed (features, daily archive, join; CRPS with ensemble spread {c['ensemble']:.3f} "
          f"vs three-model spread {c['emos']:.3f} on synthetic data)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "self-check":
        self_check()
    elif cmd == "archive":
        print(archive_today())
    elif cmd == "train":
        train()
    else:
        print(status())
