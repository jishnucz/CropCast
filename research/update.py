"""Daily data update. Safe to run every day.

Every run:     log today's forecast for every location (prospective record), send morning alerts, fetch new NWP
               forecasts / ERA5 / NASA POWER / IMD station / IMD gridded rain  ->  rebuild pairs  ->  verify logged
               live forecasts (research.monitor)
Only on request (the run logs when one is due; nothing is deployed automatically, so the model farmers see
never changes without a decision; docs/audit/Q_current_state_audit.md risk 1):
  --refit      refit the served forecast on all data and deploy it (minutes)
  --full       full re-evaluation: cross-validation, significance, hazard experiments, rain-truth comparison, the
               served forecast's verification and deployment, paper tables (hours; rewrites research/results/)

Usage: python -m research.update [--refit] [--full] [--no-fetch]
A lock file stops two runs overlapping. Progress goes to research/results/update_log.txt.
The backend reloads models automatically when backend/nwp_models/meta.json changes.
"""
import argparse
import datetime as dt
import json
import os
import pickle
import sys
import time
import traceback

import numpy as np
import pandas as pd

from .config import MODELS_DIR, PROCESSED, RESULTS

REFIT_DAYS = 7    # models older than this (in data days) are refitted
FULL_DAYS = 30    # metrics older than this (in calendar days) trigger a full re-evaluation
LOCK = RESULTS / "update.lock"
LOGFILE = RESULTS / "update_log.txt"


def _alive(pid):
    """Is a process with this id running? (A run killed by shutdown leaves its lock behind.)"""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    with open(LOGFILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def refit():
    """Retrain the currently deployed methods on all pairs. Writes meta.json last so the backend reloads once."""
    from . import evaluate as E
    from . import experiments as X
    from .config import EVENTS
    E.configure()
    df = pd.read_csv(PROCESSED / "pairs.csv.gz", parse_dates=["date"]).reset_index(drop=True)
    df["sin_doy"], df["cos_doy"] = np.sin(2 * np.pi * df.doy / 365), np.cos(2 * np.pi * df.doy / 365)
    meta = json.load(open(MODELS_DIR / "meta.json", encoding="utf-8"))
    if meta.get("served"):  # the served forecast: EMOS for every model subset, station calibration kept
        from . import served
        served.main(["--deploy"])
        from . import registry
        log("refit registered as a candidate; production unchanged (python -m research.registry evaluate / promote)"
            if registry.PROD.exists() else "refit served forecast (EMOS, all model subsets)")
        return
    for v, method in meta["deployed"].items():
        model = E.make(method, v).fit(E.fit_frame(df, v))
        tmp = MODELS_DIR / f"{v}.pickle.tmp"
        tmp.write_bytes(pickle.dumps(model))
        os.replace(tmp, MODELS_DIR / f"{v}.pickle")
        log(f"refit {v} ({method}) on {len(E.fit_frame(df, v))} rows")
    events = {}
    for ev, method in meta.get("event_models", {}).items():
        if X.SERVED(method):  # raw_ens is computed live; every other hazard method is a saved model
            v, op, t = EVENTS[ev]
            dfit = E.fit_frame(df, v)
            y, ok = X.outcome(dfit, v, op, t)
            events[ev] = X.make_event_model(method, v, t, op).fit(dfit[ok], y[ok])
    tmp = MODELS_DIR / "events.pickle.tmp"
    tmp.write_bytes(pickle.dumps(events))
    os.replace(tmp, MODELS_DIR / "events.pickle")
    meta["trained_through"] = str(df.date.max().date())
    meta["rain_target"] = E.rain_target_note(df)
    meta["rain_window"] = E.RAIN_WINDOW if E.RAIN_TARGET else None
    meta["refitted_at"] = dt.datetime.now().isoformat(timespec="seconds")
    tmp = MODELS_DIR / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    os.replace(tmp, MODELS_DIR / "meta.json")


def log_live():
    """Issue and log today's forecast for every verified location, so the prospective (real-time) verification in
    research.monitor has one forecast per location per day whether or not anyone opened the app."""
    from . import archive_raw
    from .config import REPO
    sys.path.insert(0, str(REPO / "backend"))
    import nwp_advisory as N
    done, failed = 0, []
    try:
        archive_raw.archive_meta()  # each model's latest run at issue time: the archived inputs get their init time
    except Exception as e:
        log(f"model metadata skipped: {e}")
    try:
        for loc in N.locations():
            N.ARCHIVE_HOOK = archive_raw.hook({"source": "scheduled", "location": loc})  # the raw inputs, as used
            try:
                N.forecast(loc, log_source="scheduled")
                done += 1
            except Exception as e:  # one location failing must not stop the others
                failed.append(f"{loc}: {str(e)[:80]}")
                continue
            try:  # shadow models: archived and verified, never shown (research/shadow.py)
                N.log_shadow(loc)
            except Exception as e:
                failed.append(f"{loc} shadow: {str(e)[:60]}")
    finally:
        N.ARCHIVE_HOOK = None
    log(f"live forecasts logged for {done} locations (raw inputs archived)" + (f"; failed {failed}" if failed else ""))
    try:  # ensemble members, collected until research.ensemble has enough days to train on
        from . import ensemble
        s = ensemble.archive_today()
        log(f"ensembles archived for {s['issue_date']}: {s['rows']} rows" + (f"; failed {s['failed']}" if s["failed"] else ""))
    except Exception as e:
        log(f"ensemble archive skipped: {e}")


def full():
    """Cross-validated re-evaluation and method selection, the hazard experiments (which redeploy hazards), the
    rain-truth comparison, then a refit so every deployed model (rain on IMD) is trained the same way."""
    from . import evaluate, experiments, rain_truth
    evaluate.main()
    experiments.main()
    rain_truth.main()
    from . import paper_tables, served
    served.main()  # verification of the served forecast at the stations, then deployment
    paper_tables.main()


def due(force_refit, force_full):
    pairs_end = pd.read_csv(PROCESSED / "pairs.csv.gz", usecols=["date"], parse_dates=["date"]).date.max().date()
    meta = json.load(open(MODELS_DIR / "meta.json", encoding="utf-8"))
    trained = dt.date.fromisoformat(meta["trained_through"])
    metrics = RESULTS / "metrics.json"
    metrics_age = (time.time() - metrics.stat().st_mtime) / 86400 if metrics.exists() else 1e9
    # what is due is only reported: refits and re-evaluations deploy models, so they run only when asked for
    refit_due, full_due = (pairs_end - trained).days >= REFIT_DAYS, metrics_age > FULL_DAYS
    do_full = force_full
    do_refit = not do_full and force_refit
    log(f"pairs through {pairs_end}, models trained through {trained}, metrics {metrics_age:.0f} days old "
        f"-> refit due={refit_due} full due={full_due}; running refit={do_refit} full={do_full}"
        + ("" if do_refit or do_full or not (refit_due or full_due) else " (run with --refit or --full to do it)"))
    return do_refit, do_full


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--refit", action="store_true", help="refit deployed models even if not due")
    ap.add_argument("--full", action="store_true", help="full cross-validated re-evaluation even if not due")
    ap.add_argument("--no-fetch", action="store_true", help="skip downloading (use existing raw files)")
    a = ap.parse_args(argv)
    RESULTS.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)  # atomic: fails if another run holds the lock
    except FileExistsError:
        age_h = (time.time() - LOCK.stat().st_mtime) / 3600
        holder = LOCK.read_text().strip()
        if age_h < 12 and holder.isdigit() and _alive(int(holder)):
            log(f"another update is running (pid {holder}, lock {age_h:.1f} h old); exiting")
            return 0
        log(f"removing stale lock (pid {holder or '?'} not running or lock {age_h:.0f} h old)")
        LOCK.unlink()
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    status = 0
    try:
        log("update started")
        try:  # first, so a failed download later in the run never costs a day of the live record
            log_live()
        except Exception as e:
            log(f"live logging skipped: {e}")
        try:  # morning alerts to subscribed farmers (Web Push), only when there is something to act on
            from .config import REPO
            sys.path.insert(0, str(REPO / "backend"))
            import push
            r = push.send_morning()
            log(f"morning alerts: sent {r['sent']}, nothing to say {r['nothing_to_say']}, removed {r['removed']}, failed {r['failed']}")
        except Exception as e:
            log(f"morning alerts skipped: {e}")
        from . import dataset, fetch, monitor
        if not a.no_fetch:
            failures = fetch.main()
            if failures:
                log(f"{len(failures)} download(s) failed (kept existing data): {failures[:3]}")
            try:  # official IMD district forecasts from the last two weeks' KAU bulletins (for the comparison)
                from . import fetch_bulletins
                fetch_bulletins.main(start=(dt.date.today() - dt.timedelta(days=14)).isoformat())
            except Exception as e:
                log(f"bulletin download skipped: {e}")
            try:  # IMD's block-level forecast: replaced daily and not archived by IMD, so each issue is kept here
                from . import fetch_imd_blocks
                log(f"IMD block forecast: {fetch_imd_blocks.main()}")
            except Exception as e:
                log(f"IMD block forecast skipped: {e}")
        dataset.main()
        log("pairs rebuilt")
        try:
            monitor.main()
        except Exception as e:  # verification of live forecasts is informative, never blocking
            log(f"monitor skipped: {e}")
        try:  # the verification database: archived forecasts matched to station reports (research/verify)
            from .verify.__main__ import main as verify
            verify(["--fetch-imerg"])  # Ogimet is fetched above; IMERG Late only here
            log("verification database updated")
        except Exception as e:
            log(f"verification skipped: {e}")
        do_refit, do_full = due(a.refit, a.full)
        if do_full:
            log("full re-evaluation started (this takes a few hours)")
            full()
            log("full re-evaluation finished")
        elif do_refit:
            refit()
            log("refit finished")
        log("update finished")
    except Exception:
        log("update FAILED:\n" + traceback.format_exc())
        status = 1
    finally:
        LOCK.unlink(missing_ok=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
