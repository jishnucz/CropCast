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


def candidate_from(df, u=None, res=None, note="candidate"):
    """Fit the served pack on df into the registry as a candidate (u, res: station maps from a fresh evaluation;
    without them the champion's maps are kept). Production does not change."""
    from . import served
    tmp = REG / "_building"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    served.deploy(df, u, res, dest=tmp)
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
        (ma, sa, _), (mb, sb, _) = pa.params(df, v), pb.params(df, v)
        ok = ~np.isnan(ma) & ~np.isnan(mb)
        mean_a, mean_b = pa.mean(v, ma[ok], sa[ok], season[ok]), pb.mean(v, mb[ok], sb[ok], season[ok])
        out[v] = {"rows": int(ok.sum()), "mean_abs_diff": float(np.abs(mean_a - mean_b).mean()),
                  "sigma_ratio": float(np.median(sa[ok] / sb[ok]))}
    return out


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
    # skill on forecasts made after both cut-offs from archived as-issued inputs (audit O 4.2, gate B)
    # shortcut: the replay of a candidate on archived inputs is not built yet, so skill reports no eligible days; with
    # on_insufficient_data = reject the champion stays unless the owner overrides (logged)
    skill = {"verdict": "insufficient_data", "eligible_days": 0, "min_days": crit["evaluation"]["min_days"]}
    passed = cons_ok and skill["verdict"] == "non_inferior"
    status = "passed" if passed else "rejected"
    rep = {"version": version, "champion": champ, "criteria_version": crit["version"], "criteria_sha256": sha256(CRITERIA),
           "consistency": cons, "consistency_ok": cons_ok, "skill": skill, "status": status,
           "reasons": ([] if cons_ok else ["forecasts differ from the champion's beyond the consistency limits"]) +
                      ([] if skill["verdict"] == "non_inferior" else [f"skill: {skill['verdict']} ({skill['eligible_days']} of "
                                                                      f"{skill['min_days']} days after both cut-offs)"])}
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
