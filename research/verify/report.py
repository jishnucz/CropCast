"""What the verification database says (docs/audit/N_operational_dashboard.md 5-6, O 6): summaries with the minimum-
sample rules, paired comparisons, yesterday's view, pipeline status, the daily quality report and drift alerts.

Every result carries its reference (source and category), archive class and match class; references are never pooled.
Summaries are computed on request from forecast_verification (shortcut: add the pre-aggregated model_performance_daily
table of audit M 7.2 when verification rows pass about a million).
"""
import datetime as dt
import json

import numpy as np
from scipy import stats

from .. import metrics as M
from . import synop

RULES = {"days_hidden": 30, "days_ok": 90, "events_hidden": 20, "pairs_calibrated": 100}  # audit N 5


def sample_rule(n_days):
    return "hidden" if n_days < RULES["days_hidden"] else "early" if n_days < RULES["days_ok"] else "ok"


def _rows(con, variable=None, model=None, location=None, lead=None, reference="ogimet", match_class="exact",
          archive_class="as_issued", date_from=None, date_to=None, lead_type=None):
    w, a = ["v.reference_source = ?", "v.match_class = ?", "fr.archive_class = ?"], [reference, match_class, archive_class]
    for col, val in (("fv.variable", variable), ("fr.model_name", model), ("fr.location_id", location),
                     ("fv.lead_day", lead), ("fv.lead_type", lead_type)):
        if val is not None:
            w.append(f"{col} = ?")
            a.append(val)
    if date_from:
        w.append("fv.label_date >= ?"); a.append(date_from)
    if date_to:
        w.append("fv.label_date <= ?"); a.append(date_to)
    # the latest verification of each forecast value (a revised observation supersedes the earlier score)
    q = ("SELECT fr.model_name, fr.upstream_model, fr.location_id, fr.served, fv.variable, fv.accumulation_window, fv.label_date,"
         " fv.lead_day, fv.lead_type, v.forecast, v.observed, v.error, v.absolute_error, v.squared_error, v.crps, v.in80, v.in90,"
         " v.events_json, v.reference_category FROM forecast_verification v JOIN forecast_values fv ON fv.id = v.forecast_value_id"
         " JOIN forecast_runs fr ON fr.id = fv.forecast_run_id WHERE " + " AND ".join(w) +
         " AND v.id = (SELECT MAX(id) FROM forecast_verification WHERE forecast_value_id = v.forecast_value_id AND"
         " reference_source = v.reference_source)")
    return [dict(r) for r in con.execute(q, a)]


def _ci(daily):
    if len(daily) < 8:
        return None
    lo, hi = M.block_bootstrap_ci(np.asarray(daily))
    return [float(lo), float(hi)]


def summary(con, group_by=("model_name", "variable", "lead_day"), **filters):
    rows = _rows(con, **filters)
    groups = {}
    for r in rows:
        groups.setdefault(tuple(r[g] for g in group_by), []).append(r)
    out = []
    for key, g in sorted(groups.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        days = sorted({r["label_date"] for r in g})
        by_day = {d: [r for r in g if r["label_date"] == d] for d in days}
        mae_d = [np.mean([r["absolute_error"] for r in by_day[d]]) for d in days]
        crps_d = [np.mean([r["crps"] for r in by_day[d]]) for d in days]
        cov = [r["in80"] for r in g if r["in80"] is not None]
        out.append(dict(zip(group_by, key)) | {
            "n_days": len(days), "n_pairs": len(g), "sample_rule": sample_rule(len(days)),
            "mae": float(np.mean([r["absolute_error"] for r in g])), "mae_ci": _ci(mae_d),
            "rmse": float(np.sqrt(np.mean([r["squared_error"] for r in g]))),
            "bias": float(np.mean([r["error"] for r in g])),
            "crps": float(np.mean([r["crps"] for r in g])), "crps_ci": _ci(crps_d),
            "coverage80": float(np.mean(cov)) if cov else None, "n_coverage": len(cov),
            "reference_category": sorted({r["reference_category"] for r in g})})
    return {"meta": {"reference_source": filters.get("reference", "ogimet"), "match_class": filters.get("match_class", "exact"),
                     "archive_class": filters.get("archive_class", "as_issued"), "rules": RULES}, "rows": out}


def days_needed(delta, sd_lr, alpha=0.05, power=0.8):
    """Days for a two-sided test to detect `delta` with long-run SD `sd_lr` (formula of audit Q, risk 9)."""
    if not delta or not np.isfinite(delta) or not sd_lr:
        return None
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return int(np.ceil((z * sd_lr / abs(delta)) ** 2))


def compare(con, a, b, variable, **filters):
    """Paired daily mean CRPS difference a - b on identical (location, date, lead, window) rows."""
    ra, rb = (_rows(con, model=m, variable=variable, **filters) for m in (a, b))
    key = lambda r: (r["location_id"], r["label_date"], r["lead_day"], r["accumulation_window"])
    ib = {key(r): r for r in rb}
    pairs = [(r["label_date"], r["crps"] - ib[key(r)]["crps"]) for r in ra if key(r) in ib]
    days = sorted({d for d, _ in pairs})
    d = np.array([np.mean([x for dd, x in pairs if dd == day]) for day in days])
    out = {"a": a, "b": b, "variable": variable, "n_days": len(days), "n_pairs": len(pairs)}
    if len(days) < 8:
        return out | {"verdict": "insufficient_data"}
    stat, p = M.diebold_mariano(d)
    e = d - d.mean()
    v = e @ e / len(d) + sum(2 * (1 - k / 8) * (e[k:] @ e[:-k]) / len(d) for k in range(1, 8))
    verdict = ("insufficient_data" if len(days) < RULES["days_ok"] else
               ("a_better" if d.mean() < 0 else "b_better") if p < 0.05 else "no_detectable_difference")
    return out | {"delta": float(d.mean()), "ci95": _ci(d), "dm_p": float(p), "verdict": verdict,
                  "days_needed_estimate": days_needed(float(d.mean()), float(np.sqrt(max(v, 0))))}


def daily(con, location, label_date, reference="ogimet"):
    """Yesterday's view: each observation with every as-issued lead-1 forecast for it (issue-based leads)."""
    obs = [dict(r) for r in con.execute(
        "SELECT o.* FROM weather_observations o WHERE o.location_id = ? AND o.label_date = ? AND o.source = ? AND o.revision ="
        " (SELECT MAX(revision) FROM weather_observations x WHERE x.source = o.source AND x.station_id = o.station_id AND"
        "  x.variable = o.variable AND x.accumulation_window = o.accumulation_window AND x.label_date = o.label_date)",
        (location, label_date, reference))]
    out = []
    for o in obs:
        fc = [dict(r) for r in con.execute(
            "SELECT fr.model_name, fr.served, fr.model_version, fr.init_time_utc, fv.accumulation_window, fv.value, v.error,"
            " v.match_class FROM forecast_verification v JOIN forecast_values fv ON fv.id = v.forecast_value_id JOIN forecast_runs"
            " fr ON fr.id = fv.forecast_run_id WHERE v.observation_id = ? AND fv.lead_type = 'issue' AND fv.lead_day = 1"
            " AND fr.archive_class = 'as_issued' ORDER BY fr.served DESC, fr.model_name", (o["id"],))]
        out.append({"variable": o["variable"], "window": o["accumulation_window"], "observed": o["value"], "unit": o["unit"],
                    "qc_status": o["qc_status"], "revision": o["revision"], "category": o["source_category"], "forecasts": fc})
    pending = con.execute(
        "SELECT COUNT(*) FROM forecast_values fv JOIN forecast_runs fr ON fr.id = fv.forecast_run_id JOIN verification_status_history h"
        " ON h.forecast_value_id = fv.id WHERE fr.location_id = ? AND fv.label_date = ? AND h.reference_source = ? AND"
        " h.status = 'awaiting_observation' AND h.id = (SELECT MAX(id) FROM verification_status_history WHERE forecast_value_id ="
        " fv.id AND reference_source = ?)", (location, label_date, reference, reference)).fetchone()[0]
    return {"location": location, "date": label_date, "reference": reference, "observations": out, "forecasts_awaiting": pending}


def status(con):
    one = lambda q, *a: con.execute(q, a).fetchone()[0]
    return {
        "last_issue_date": one("SELECT MAX(issue_date_ist) FROM forecast_runs WHERE served = 1"),
        "record_start": {r[0]: r[1] for r in con.execute(
            "SELECT location_id, MIN(issue_date_ist) FROM forecast_runs WHERE served = 1 GROUP BY location_id")},
        "issue_days": one("SELECT COUNT(DISTINCT issue_date_ist) FROM forecast_runs WHERE served = 1"),
        "runs_archived": one("SELECT COUNT(*) FROM forecast_runs WHERE endpoint = 'single-runs'"),
        "latest_run": one("SELECT MAX(init_time_utc) FROM forecast_runs WHERE endpoint = 'single-runs'"),
        "last_observation": {r[0]: r[1] for r in con.execute(
            "SELECT location_id, MAX(label_date) FROM weather_observations GROUP BY location_id")},
        "awaiting_by_reference": (aw := {r[0]: r[1] for r in con.execute(
            "SELECT h.reference_source, COUNT(*) FROM verification_status_history h WHERE h.status = 'awaiting_observation' AND"
            " h.id = (SELECT MAX(id) FROM verification_status_history WHERE forecast_value_id = h.forecast_value_id AND"
            " reference_source = h.reference_source) GROUP BY h.reference_source")}),
        "awaiting": sum(aw.values()),
        "verified": one("SELECT COUNT(DISTINCT forecast_value_id) FROM forecast_verification"),
        "alerts": [dict(r) for r in con.execute("SELECT raised_utc, kind, level, subject FROM alerts ORDER BY id DESC LIMIT 20")],
    }


def quality_report(con, day):
    """Expected against received for one IST date (audit L 7)."""
    locs = [r[0] for r in con.execute("SELECT DISTINCT location_id FROM forecast_runs WHERE endpoint = 'single-runs'")]
    runs = [r for r in con.execute("SELECT model_name, location_id, init_time_utc FROM forecast_runs WHERE endpoint ="
                                   " 'single-runs' AND substr(init_time_utc, 1, 10) = ?", (day,))]
    issued = {r[0] for r in con.execute("SELECT location_id FROM forecast_runs WHERE served = 1 AND issue_date_ist = ?", (day,))}
    rep = {"date": day, "single_runs_expected": 2 * 3 * len(locs), "single_runs_received": len(runs),
           "issue_locations_expected": len(locs), "issue_locations_received": len(issued),
           "missing_issue": sorted(set(locs) - issued),
           "observations": {r[0]: r[1] for r in con.execute(
               "SELECT location_id, COUNT(*) FROM weather_observations WHERE label_date = ? GROUP BY location_id", (day,))}}
    con.execute("INSERT INTO data_quality_reports (report_date, created_utc, json) VALUES (?, ?, ?)",
                (day, dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), json.dumps(rep)))
    con.commit()
    return rep


def coverage80(rows, today, days=60):
    """80% interval coverage over the last `days` days, or None below RULES["pairs_calibrated"] pairs (audit O 6)."""
    since = (today - dt.timedelta(days=days)).isoformat()
    x = [r["in80"] for r in rows if r["in80"] is not None and r["label_date"] > since]
    return float(np.mean(x)) if len(x) >= RULES["pairs_calibrated"] else None


def _alert(con, kind, level, subject, detail):
    con.execute("INSERT OR IGNORE INTO alerts (raised_utc, kind, level, subject, detail_json) VALUES (?, ?, ?, ?, ?)",
                (dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), kind, level, subject, json.dumps(detail)))


def drift(con, today=None):
    """Drift and pipeline alerts (audit O 6). Thresholds are the proposals there; alerts are one-off per subject."""
    today = today or (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date()
    raised = []
    # a station that stopped reporting: no observation for 3 days
    for loc, last in con.execute("SELECT location_id, MAX(label_date) FROM weather_observations WHERE source = 'ogimet'"
                                 " GROUP BY location_id"):
        if (today - dt.date.fromisoformat(last)).days > 3:
            _alert(con, "station_silent", "amber", f"{loc} since {last}", {"last_observation": last}); raised.append(loc)
    # the provider returned a different grid cell for a location and model
    for model, loc, n in con.execute("SELECT model_name, location_id, COUNT(DISTINCT printf('%.4f,%.4f', cell_lat, cell_lon))"
                                     " FROM forecast_runs WHERE endpoint = 'single-runs' GROUP BY model_name, location_id"):
        if n > 1:
            _alert(con, "grid_cell_changed", "amber", f"{model} at {loc}", {"distinct_cells": n}); raised.append(model)
    # a model missing from the archive in the last 2 days
    for m in ("gfs_seamless", "ecmwf_ifs025", "icon_seamless"):
        got = con.execute("SELECT COUNT(*) FROM forecast_runs WHERE endpoint = 'single-runs' AND model_name = ? AND"
                          " init_time_utc >= ?", (m, (today - dt.timedelta(days=2)).isoformat())).fetchone()[0]
        if not got and con.execute("SELECT COUNT(*) FROM forecast_runs WHERE endpoint = 'single-runs'").fetchone()[0]:
            _alert(con, "model_missing", "amber", f"{m} since {today - dt.timedelta(days=2)}", {}); raised.append(m)
    # the served forecast, one day ahead: 80% range holding outside 0.70-0.90 over 60 days with >= 100 pairs, and
    # bias by a CUSUM of the daily mean error once 30 days exist (k = 0.5 sd, h = 5 sd)
    for var in ("tmax", "tmin", "precip"):
        rows = _rows(con, variable=var, model="served", match_class="TEMP_DAY_APPROX" if var != "precip" else "exact",
                     lead=1, lead_type="issue")
        cov = coverage80(rows, today)
        if cov is not None and not 0.70 <= cov <= 0.90:
            _alert(con, "coverage_drift", "red", f"served {var}", {"coverage80": round(cov, 3), "days": 60}); raised.append(var)
        days = sorted({r["label_date"] for r in rows})
        if len(days) < 30:
            continue
        e = np.array([np.mean([r["error"] for r in rows if r["label_date"] == d]) for d in days])
        sd = e.std(ddof=1) or 1.0
        hi = lo = 0.0
        for x in e - e[:-14].mean() if len(e) > 44 else e - e.mean():
            hi, lo = max(0.0, hi + x - 0.5 * sd), min(0.0, lo + x + 0.5 * sd)
            if hi > 5 * sd or -lo > 5 * sd:
                _alert(con, "bias_shift", "red", f"served {var}", {"days": len(days)}); raised.append(var)
                break
    con.commit()
    return raised
