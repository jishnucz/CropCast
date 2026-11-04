"""Match archived forecasts to station observations and score them (docs/audit/M_verification_engine.md 2-7).

A forecast is compared only with an observation of the same location, variable, window and label date ('exact'), or,
for the served temperature (IST calendar day) against the station's 17:30 / 08:30 IST reports, the declared
approximate pair 'TEMP_DAY_APPROX' (reported apart, never pooled). No observation, no score: the record waits
(awaiting_observation) and, after the deadline, is rejected with reason no_observation; nothing is estimated.
Status changes are appended to verification_status_history; observation_received and qc_pending happen within one
matcher run, so only the outcome is written (shortcut: record them too if QC ever becomes a separate step).
"""
import datetime as dt
import json

import numpy as np

from .. import metrics as M
from . import synop, windows as W

METRIC_VERSION = "1"
LV = np.round(np.arange(1, 20) * 0.05, 2)
DEADLINES = {"ogimet": 10, "era5": 20, "imerg_late": 3}  # days after the window: late SYNOP reports, ERA5T's ~5-day
# lag, IMERG Late's ~14 h (audit M 6.2)
# same thresholds as backend/nwp_advisory.py EVENTS (checked in research/verify/test_verify.py)
EVENTS = {"heavy_rain_64": ("precip", ">=", 64.5), "rain_35": ("precip", ">=", 35.5), "heat_35": ("tmax", ">=", 35.0),
          "heat_36": ("tmax", ">=", 36.0), "dry_day": ("precip", "<", 1.0), "rain_5": ("precip", ">=", 5.0),
          "rain_2.5": ("precip", ">=", 2.5)}
ALLOWED = {None: {"awaiting_observation", "verified", "rejected"},
           "awaiting_observation": {"verified", "rejected"},
           "verified": {"revised_observation_available"},
           "revised_observation_available": {"verified", "rejected"},
           "rejected": {"revised_observation_available"}}
# reference -> locations it covers (None: every location). Never pooled: every score carries its reference and category
REFERENCES = {"ogimet": tuple(synop.STATIONS.values()), "era5": None, "imerg_late": None}


def check_transition(cur, new):
    if new not in ALLOWED.get(cur, set()):
        raise ValueError(f"status {cur!r} -> {new!r} is not allowed")


def obs_window(window, reference="ogimet"):
    """(observation window, match class) a forecast window may be compared with, or None. ERA5 is hourly, so every
    window exists there exactly; a station reports only its own windows."""
    if reference == "era5":
        return (window, "exact") if window in W.SPANS or window.startswith("INST_") else None
    if reference == "imerg_late":  # satellite rain, summed over the gauge window only
        return (window, "exact") if window == "RAIN_0830" else None
    if window in W.SPANS and window not in ("TMAX_ISTDAY", "TMIN_ISTDAY") or window.startswith("INST_"):
        return window, "exact"
    for (fw, ow), cls in W.APPROX.items():
        if fw == window:
            return ow, cls
    return None  # e.g. RAIN_UNKNOWN: a logged rain forecast whose window was not recorded


def score(variable, value, quantiles_json, probabilities_json, y):
    """Errors, CRPS (19 quantile levels, as research.metrics), PIT, interval hits and event pairs for one forecast."""
    out = {"observed": y}
    if quantiles_json:
        q = np.asarray(json.loads(quantiles_json), dtype=float)
        med = float(q[9])
        out |= {"crps": float(M.qs_crps(np.array([y]), q[None, :], LV)[0]),
                "pit": float(M.prob_exceed(q[None, :], LV, y, "<")[0]),
                "in80": int(q[1] <= y <= q[17]), "in90": int(q[0] <= y <= q[18])}
    else:
        med = float(value)
        out |= {"crps": abs(med - y), "pit": None, "in80": None, "in90": None}
    e = med - y
    out |= {"forecast": med, "error": e, "absolute_error": abs(e), "squared_error": e * e}
    ev = {}
    for k, p in (json.loads(probabilities_json) if probabilities_json else {}).items():
        v, op, t = EVENTS.get(k, (None, None, None))
        if v == variable and p is not None:
            ev[k] = [float(p), int(y >= t if op == ">=" else y < t)]
    out["events_json"] = json.dumps(ev) if ev else None
    return out


def match(con, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    counts = {"verified": 0, "awaiting": 0, "rejected": 0, "revised": 0}
    for ref, locs in REFERENCES.items():
        for k, v in _match_reference(con, now, ref, locs).items():
            counts[k] += v
    con.commit()
    return counts


def _match_reference(con, now, ref, locs):
    where = f"fr.location_id IN ({','.join('?' * len(locs))}) AND " if locs else ""
    q = ("SELECT fv.id, fv.variable, fv.accumulation_window, fv.label_date, fv.valid_end_utc, fv.value, fv.quantiles_json,"
         " fv.probabilities_json, fr.location_id FROM forecast_values fv JOIN forecast_runs fr ON fr.id = fv.forecast_run_id"
         f" WHERE {where}NOT EXISTS (SELECT 1 FROM verification_status_history h WHERE h.forecast_value_id = fv.id AND"
         "  h.reference_source = ? AND h.id = (SELECT MAX(id) FROM verification_status_history WHERE forecast_value_id ="
         "  fv.id AND reference_source = ?) AND (h.status = 'rejected' AND h.reason = 'no_observation' OR h.status = 'verified'"
         "  AND fv.label_date < ?))")  # verified more than 100 days ago: no revision expected any more (ERA5 final ~3 months)
    counts = {"verified": 0, "awaiting": 0, "rejected": 0, "revised": 0}
    stamp = now.isoformat(timespec="seconds")
    settled = (now - dt.timedelta(days=100)).date().isoformat()
    for fv in con.execute(q, (*(locs or ()), ref, ref, settled)).fetchall():
        ow = obs_window(fv["accumulation_window"], ref)
        if not ow:
            continue
        window, cls = ow
        obs = con.execute("SELECT * FROM weather_observations WHERE source = ? AND location_id = ? AND variable = ? AND"
                          " accumulation_window = ? AND label_date = ? ORDER BY revision DESC LIMIT 1",
                          (ref, fv["location_id"], fv["variable"], window, fv["label_date"])).fetchone()
        last = con.execute("SELECT h.status, v.observation_id FROM verification_status_history h LEFT JOIN forecast_verification v"
                           " ON v.id = h.verification_id WHERE h.forecast_value_id = ? AND h.reference_source = ? ORDER BY h.id DESC"
                           " LIMIT 1", (fv["id"], ref)).fetchone()
        cur = last["status"] if last else None

        def status(new, reason=None, vid=None):
            nonlocal cur
            check_transition(cur, new)
            con.execute("INSERT INTO verification_status_history (forecast_value_id, reference_source, status, reason,"
                        " verification_id, at_utc) VALUES (?, ?, ?, ?, ?, ?)", (fv["id"], ref, new, reason, vid, stamp))
            cur = new

        if obs is None:
            late = now > dt.datetime.fromisoformat(fv["valid_end_utc"]) + dt.timedelta(days=DEADLINES[ref])
            if late and cur in (None, "awaiting_observation"):
                status("rejected", "no_observation")
                counts["rejected"] += 1
            elif cur is None:
                status("awaiting_observation")
                counts["awaiting"] += 1
            continue
        if cur == "verified" and last["observation_id"] == obs["id"]:
            continue  # already scored against this observation revision
        if cur == "rejected" and last["observation_id"] is None and obs["qc_status"] == "failed":
            continue
        if cur in ("verified", "rejected"):
            status("revised_observation_available")
            counts["revised"] += 1
        if obs["qc_status"] == "failed":
            status("rejected", "observation_failed_qc")
            counts["rejected"] += 1
            continue
        s = score(fv["variable"], fv["value"], fv["quantiles_json"], fv["probabilities_json"], obs["value"])
        c = con.execute("INSERT OR IGNORE INTO forecast_verification (forecast_value_id, observation_id, observation_revision,"
                        " reference_source, reference_category, match_class, forecast, observed, error, absolute_error,"
                        " squared_error, crps, pit, in80, in90, events_json, metric_code_version, created_utc) VALUES"
                        " (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (fv["id"], obs["id"], obs["revision"], ref, obs["source_category"], cls, s["forecast"],
                         s["observed"], s["error"], s["absolute_error"], s["squared_error"], s["crps"], s["pit"], s["in80"],
                         s["in90"], s["events_json"], METRIC_VERSION, stamp))
        vid = c.lastrowid if c.rowcount else con.execute(
            "SELECT id FROM forecast_verification WHERE forecast_value_id = ? AND observation_id = ? AND metric_code_version = ?",
            (fv["id"], obs["id"], METRIC_VERSION)).fetchone()[0]
        status("verified", None, vid)
        counts["verified"] += 1
    return counts
