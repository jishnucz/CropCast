"""Model registry and promotion gate (docs/audit/O_continuous_learning.md sections 4-5).

backend/nwp_models/production.json names the version farmers get. The backend loads that version from
backend/nwp_models/registry/<version>/ after checking every file's SHA-256, so a research run that writes model files
cannot change production. A refit is registered as a candidate; it reaches farmers only through `promote`, which needs
a passed gate or an explicit override with a reason. Every step is appended to registry/log.jsonl; nothing is deleted.

Usage:
  python -m research.registry status
  python -m research.registry register-current         the model in production now becomes the first champion
  python -m research.registry candidate                refit the served forecast (with its station maps) as a candidate
  python -m research.registry evaluate <version>       the gate (research/promotion_criteria.yaml)
  python -m research.registry promote <version> [--override "reason"]
  python -m research.registry rollback --reason "..." [--to <version>]
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd
import yaml

from .config import MODELS_DIR, PROCESSED, REPO, RESULTS, VARS
from .freeze import sha256

REG = MODELS_DIR / "registry"
PROD = MODELS_DIR / "production.json"
LOG = REG / "log.jsonl"
FILES = ("served.pickle", "meta.json", "climatology_mean.csv", "locations.csv")
CRITERIA = REPO / "research" / "promotion_criteria.yaml"


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _event(kind, version, **kw):
    REG.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": _now(), "event": kind, "version": version} | kw) + "\n")


def events():
    return [json.loads(x) for x in LOG.read_text(encoding="utf-8").splitlines()] if LOG.exists() else []


def state(version):
    """candidate | passed | rejected, from the latest evaluation (champion and history are in production.json / the log)."""
    st = None
    for e in events():
        if e["version"] == version:
            st = {"registered": "candidate", "evaluated": e.get("status"), "promoted": "champion"}.get(e["event"], st)
    return st


def production():
    return json.loads(PROD.read_text(encoding="utf-8")) if PROD.exists() else None


def manifest(version):
    return json.loads((REG / version / "manifest.json").read_text(encoding="utf-8"))


def verify(version):
    """Files of a version whose SHA-256 no longer matches its manifest (empty = intact)."""
    m = manifest(version)
    return [f for f, h in m["files"].items() if not (REG / version / f).exists() or sha256(REG / version / f) != h]


def _commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    except OSError:
        return None


def register(src, note):
    """Copy a model pack (FILES) into the registry; the same content always gives the same version."""
    meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
    files = {f: sha256(src / f) for f in FILES if (src / f).exists()}
    version = f"served-{meta.get('trained_through')}-{files['served.pickle'][:8]}"
    dest = REG / version
    if dest.exists():
        return version
    dest.mkdir(parents=True)
    for f in files:
        shutil.copy2(src / f, dest / f)
    (dest / "manifest.json").write_text(json.dumps({
        "version": version, "created_utc": _now(), "files": files, "trained_through": meta.get("trained_through"),
        "refitted_at": meta.get("refitted_at"), "calibration": meta.get("calibration"), "rain_target": meta.get("rain_target"),
        "code_commit": _commit(), "note": note}, indent=1), encoding="utf-8")
    _event("registered", version, note=note)
    return version


def _write_production(version, reason, previous):
    bad = verify(version)
    if bad:
        raise SystemExit(f"{version}: files changed since registration: {bad}")
    tmp = PROD.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": version, "promoted_utc": _now(), "reason": reason, "previous": previous,
                               "criteria_sha256": sha256(CRITERIA) if CRITERIA.exists() else None}, indent=1), encoding="utf-8")
    os.replace(tmp, PROD)
    # readers of backend/nwp_models/meta.json (paper tables, /api/research/results, research.update) see production too
    for f in sorted(manifest(version)["files"], key=lambda x: x == "meta.json"):  # meta.json last
        t = MODELS_DIR / f"{f}.tmp"
        shutil.copy2(REG / version / f, t)
        os.replace(t, MODELS_DIR / f)
    _event("promoted", version, reason=reason, previous=previous)


def register_current():
    v = register(MODELS_DIR, "production when the registry started")
    if not PROD.exists():
        _write_production(v, "first champion: the model in production when the registry started", None)
    return v


def candidate_from(df, u=None, res=None, note="candidate", station_vars=None):
    """Fit the served pack on df into the registry as a candidate (u, res: station maps from a fresh evaluation;
    without them the champion's maps are kept; station_vars: see research.served.deploy). Production does not change."""
    from . import served
    tmp = REG / "_building"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    served.deploy(df, u, res, dest=tmp, station_vars=station_vars)
    for f in ("climatology_mean.csv", "locations.csv"):
        shutil.copy2(MODELS_DIR / f, tmp / f)
    v = register(tmp, note)
    shutil.rmtree(tmp, ignore_errors=True)
    return v


def candidate():
    """Refit the served forecast on all pairs, with station maps from a fresh cross-validation (minutes). Nothing in
    production or research/results changes."""
    from . import served
    df = pd.read_csv(PROCESSED / "pairs.csv.gz", parse_dates=["date"]).reset_index(drop=True)
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    res, u = served.evaluate(df)
    return candidate_from(df, u, res, "refit on all pairs with new station maps (research.registry candidate)")


def _pack(version):
    import io
    import pickle

    import research.served as rs

    class U(pickle.Unpickler):  # packs saved by `python -m research.served` name __main__
        def find_class(self, module, name):
            return getattr(rs, name) if module == "__main__" and hasattr(rs, name) else super().find_class(module, name)
    return U(io.BytesIO((REG / version / "served.pickle").read_bytes())).load()


def consistency(a, b, days):
    """Forecast means and spreads of two versions on the last `days` days of station rows (all three models present)."""
    from .config import STATIONS
    from .served import season_of
    df = pd.read_csv(PROCESSED / "pairs.csv.gz", parse_dates=["date"])
    df = df[df.location.isin(list(STATIONS)) & (df.date > df.date.max() - pd.Timedelta(days=days))].reset_index(drop=True)
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    for m in ("gfs", "ecmwf", "icon"):  # the served rain model reads the 08:30 window (as backend/nwp_advisory.py)
        df[f"precip_{m}"] = df[f"precip0830_{m}"]
    pa, pb = _pack(a), _pack(b)
    season = season_of(df.date)
    out = {}
    for v in VARS:
        loc = df.location.values
        (ma, sa, _), (mb, sb, _) = pa.params(df, v, loc), pb.params(df, v, loc)
        ok = ~np.isnan(ma) & ~np.isnan(mb)
        mean_a, mean_b = pa.mean(v, ma[ok], sa[ok], season[ok], loc[ok]), pb.mean(v, mb[ok], sb[ok], season[ok], loc[ok])
        out[v] = {"rows": int(ok.sum()), "mean_abs_diff": float(np.abs(mean_a - mean_b).mean()),
                  "sigma_ratio": float(np.median(sa[ok] / sb[ok]))}
    return out


SHORT_M = {"gfs_seamless": "gfs", "ecmwf_ifs025": "ecmwf", "icon_seamless": "icon"}
_WIN = "CASE fv.variable WHEN 'tmax' THEN 'TMAX_ISTDAY' WHEN 'tmin' THEN 'TMIN_ISTDAY' ELSE 'RAIN_0830' END"
_OBS = "CASE o.variable WHEN 'tmax' THEN 'TMAX_SYNOP12' WHEN 'tmin' THEN 'TMIN_SYNOP03' ELSE 'RAIN_0830' END"


def replay_inputs(con):
    """The raw NWP day values each scheduled 07:00 issue was made from (the live log, as ingested by research.verify),
    one row per location, issue date, valid date and lead, joined to the station observation of that day."""
    raw = pd.read_sql_query(
        "SELECT fr.id AS run, fr.location_id AS location, fr.issue_date_ist AS issued, fr.model_name AS model, fv.variable,"
        " fv.label_date AS date, fv.lead_day AS lead, fv.value FROM forecast_values fv JOIN forecast_runs fr ON"
        " fr.id = fv.forecast_run_id WHERE fr.endpoint = 'live-log' AND fr.served = 0 AND fv.value_type = 'raw'"
        f" AND fr.model_name IN ('gfs_seamless', 'ecmwf_ifs025', 'icon_seamless') AND fv.accumulation_window = {_WIN}", con)
    if raw.empty:
        return raw
    raw = raw[raw.run == raw.groupby(["location", "issued", "model"]).run.transform("min")]  # first issue of a day
    raw["col"] = np.where(raw.variable == "precip", "precip0830_", raw.variable + "_") + raw.model.map(SHORT_M)
    X = raw.pivot_table(index=["location", "issued", "date", "lead"], columns="col", values="value").reset_index()
    obs = pd.read_sql_query(
        "SELECT o.location_id AS location, o.label_date AS date, o.variable, o.value FROM weather_observations o WHERE"
        f" o.source = 'ogimet' AND o.qc_status = 'passed' AND o.accumulation_window = {_OBS} AND o.revision = (SELECT"
        " MAX(revision) FROM weather_observations x WHERE x.source = o.source AND x.station_id = o.station_id AND"
        " x.variable = o.variable AND x.accumulation_window = o.accumulation_window AND x.label_date = o.label_date)", con)
    if obs.empty:
        return obs
    obs = obs.pivot_table(index=["location", "date"], columns="variable", values="value").add_prefix("stn_").reset_index()
    return X.merge(obs, on=["location", "date"], how="inner")


def replay(version, X):
    """19-quantile forecasts a registry version would have issued for replay inputs X (features built as
    backend/nwp_advisory.forecast builds them), per variable."""
    from .evaluate import LV
    from .served import season_of
    pack, d = _pack(version), REG / version
    clim = pd.read_csv(d / "climatology_mean.csv").set_index(["location", "doy"])
    locs = pd.read_csv(d / "locations.csv").set_index("location")
    Z = X.copy()
    dates = pd.to_datetime(Z.date)
    Z["doy"] = np.minimum(dates.dt.dayofyear, 365).values
    Z["sin_doy"], Z["cos_doy"] = np.sin(2 * np.pi * Z.doy / 365), np.cos(2 * np.pi * Z.doy / 365)
    for c in ("latitude", "longitude", "elevation_m"):
        Z[c] = Z.location.map(locs[c])
    for m in SHORT_M.values():
        for col in (f"tmax_{m}", f"tmin_{m}", f"precip0830_{m}"):
            if col not in Z:
                Z[col] = np.nan
        Z[f"precip_{m}"] = Z[f"precip0830_{m}"]  # the served rain model reads the 08:30 window
    season = season_of(dates)
    out = {}
    for v in VARS:
        Z[f"clim_mean_{v}"] = [clim.loc[(l, int(y)), f"clim_mean_{v}"] for l, y in zip(Z.location, Z.doy)]
        mu, sd, _ = pack.params(Z, v, Z.location.values)
        q, ok = np.full((len(Z), len(LV)), np.nan), ~np.isnan(mu)
        if ok.any():
            q[ok] = pack.quantiles(v, mu[ok], sd[ok], np.asarray(season)[ok], LV, Z.location.values[ok])
        out[v] = q
    return out


def skill(candidate, champion, crit, con=None):
    """Gate B skill (audit O 4.2): both versions replayed on the same archived inputs, scored at the IMD stations, on
    valid dates after both training cut-offs plus the buffer. Non-inferior when the upper 95% CI bound of the daily mean
    CRPS difference (candidate - champion) is below the margin, for every variable."""
    from . import metrics as M
    from .evaluate import LV
    from .verify import db as vdb
    res = {"min_days": crit["evaluation"]["min_days"], "variables": {}}
    if con is None:
        if not vdb.DB.exists():
            return res | {"verdict": "insufficient_data", "eligible_days": 0}
        con = vdb.connect_readonly()
    tt = max(manifest(candidate)["trained_through"], manifest(champion)["trained_through"])
    res["after"] = (pd.Timestamp(tt) + pd.Timedelta(days=crit["evaluation"]["buffer_days"])).date().isoformat()
    X = replay_inputs(con)
    X = X[X.date > res["after"]].reset_index(drop=True) if len(X) else X
    res["eligible_days"] = int(X.date.nunique()) if len(X) else 0
    if not len(X):
        return res | {"verdict": "insufficient_data"}
    qa, qb = replay(candidate, X), replay(champion, X)
    verdicts = []
    for v in VARS:
        y = X[f"stn_{v}"].values.astype(float) if f"stn_{v}" in X else np.full(len(X), np.nan)
        ok = ~np.isnan(y) & ~np.isnan(qa[v][:, 0]) & ~np.isnan(qb[v][:, 0])
        days = int(X.date[ok].nunique())
        if days < res["min_days"]:
            res["variables"][v] = {"days": days, "verdict": "insufficient_data"}
            verdicts.append("insufficient_data")
            continue
        d = pd.Series(M.qs_crps(y[ok], qa[v][ok], LV) - M.qs_crps(y[ok], qb[v][ok], LV)).groupby(X.date[ok].values).mean()
        lo, hi = M.block_bootstrap_ci(d.values)
        margin = crit["primary_noninferiority"][v]
        verdict = "non_inferior" if hi < margin else "worse"
        res["variables"][v] = {"days": days, "delta": float(d.mean()), "ci95": [float(lo), float(hi)], "margin": margin,
                               "dm_p": float(M.diebold_mariano(d.values)[1]), "verdict": verdict}
        verdicts.append(verdict)
    overall = "worse" if "worse" in verdicts else "non_inferior" if all(x == "non_inferior" for x in verdicts) else "insufficient_data"
    return res | {"verdict": overall}


def evaluate(version):
    crit = yaml.safe_load(CRITERIA.read_text(encoding="utf-8"))
    committed = subprocess.run(["git", "log", "-1", "--format=%cI", "--", str(CRITERIA.relative_to(REPO))], cwd=REPO,
                               capture_output=True, text=True).stdout.strip()
    if not committed:
        raise SystemExit("research/promotion_criteria.yaml is not committed: criteria must exist before evaluation")
    if dt.datetime.fromisoformat(committed) > dt.datetime.fromisoformat(manifest(version)["created_utc"]):
        raise SystemExit("the criteria were committed after this candidate was trained: train a new candidate")
    champ = production()["version"]
    c = crit["consistency"]
    cons = consistency(version, champ, c["check_days"])
    cons_ok = all(cons[v]["mean_abs_diff"] <= c["max_mean_abs_diff"][v] and
                  c["sigma_ratio"][0] <= cons[v]["sigma_ratio"] <= c["sigma_ratio"][1] for v in VARS)
    # skill: both versions replayed on the archived 07:00 inputs after both cut-offs (audit O 4.2, gate B); with
    # on_insufficient_data = reject the champion stays until enough days exist, unless the owner overrides (logged)
    sk = skill(version, champ, crit)
    passed = cons_ok and sk["verdict"] == "non_inferior"
    status = "passed" if passed else "rejected"
    rep = {"version": version, "champion": champ, "criteria_version": crit["version"], "criteria_sha256": sha256(CRITERIA),
           "consistency": cons, "consistency_ok": cons_ok, "skill": sk, "status": status,
           "reasons": ([] if cons_ok else ["forecasts differ from the champion's beyond the consistency limits"]) +
                      ([] if sk["verdict"] == "non_inferior" else [f"skill: {sk['verdict']} ({sk['eligible_days']} days after both"
                                                                   f" cut-offs; {sk['min_days']} needed per variable)"])}
    out = RESULTS / "runs" / f"gate_{version}_{dt.datetime.now():%Y%m%d%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=1), encoding="utf-8")
    _event("evaluated", version, status=status, report=str(out.relative_to(REPO)).replace("\\", "/"))
    return rep


def promote(version, override=None):
    st = state(version)
    if st != "passed" and not override:
        raise SystemExit(f"{version} is '{st}': it reaches farmers only after passing the gate, or with --override \"reason\" (logged)")
    cur = production()
    _write_production(version, f"override: {override}" if st != "passed" else "passed the gate", cur["version"] if cur else None)


def rollback(reason, to=None):
    cur = production()
    target = to or (cur or {}).get("previous")
    if not target:
        raise SystemExit("no previous champion to return to")
    if target not in {e["version"] for e in events() if e["event"] == "promoted"}:
        raise SystemExit(f"{target} was never in production; use promote")
    _write_production(target, f"rollback: {reason}", cur["version"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "register-current", "candidate", "evaluate", "promote", "rollback"])
    ap.add_argument("version", nargs="?")
    ap.add_argument("--override")
    ap.add_argument("--reason")
    ap.add_argument("--to")
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(json.dumps({"production": production(), "versions": sorted(p.name for p in REG.glob("served-*")) if REG.exists() else [],
                          "recent": events()[-8:]}, indent=1))
    elif a.cmd == "register-current":
        print(register_current())
    elif a.cmd == "candidate":
        v = candidate()
        print(v)
    elif a.cmd == "evaluate":
        print(json.dumps(evaluate(a.version), indent=1))
    elif a.cmd == "promote":
        promote(a.version, a.override)
        print("production:", production()["version"])
    elif a.cmd == "rollback":
        if not a.reason:
            raise SystemExit("--reason is required")
        rollback(a.reason, a.to)
        print("production:", production()["version"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
