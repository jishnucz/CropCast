"""Daily verification pipeline: ingest forecasts and observations, match, quality report, drift alerts.

Usage: python -m research.verify [--fetch-obs] [--db PATH]
  --fetch-obs   first download the last week's SYNOP reports from Ogimet (research.fetch.fetch_ogimet, light use), and
                add IMERG Late satellite rain (research.verify.imerg; needs EARTHDATA_TOKEN)
Run by research.update (07:00) and by the archive task (14:30, after the 08:30 IST report has arrived).
"""
import argparse
import datetime as dt
import json
import subprocess

from . import db, imerg, ingest, match, report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch-obs", action="store_true")
    ap.add_argument("--fetch-imerg", action="store_true", help="IMERG only (the daily update fetches Ogimet itself)")
    ap.add_argument("--db")
    a = ap.parse_args(argv)
    if a.fetch_obs:
        from ..config import STATIONS
        from ..fetch import fetch_ogimet
        for st in STATIONS.values():
            try:
                fetch_ogimet(st)
            except Exception as e:  # a failed download keeps the existing reports; it never blocks verification
                print(f"Ogimet {st} skipped: {e}")
    con = db.connect(a.db)
    started = dt.datetime.now(dt.timezone.utc)
    out = {"archive": ingest.ingest_archive(con), "live_log": ingest.ingest_live_log(con),
           "ogimet": ingest.ingest_ogimet(con)}
    try:  # reanalysis reference for every location (network; never blocks the station verification)
        out["era5"] = ingest.ingest_era5(con)
    except Exception as e:
        out["era5"] = f"skipped: {e}"
    if a.fetch_obs or a.fetch_imerg:
        try:  # satellite rain reference (network; never blocks the station verification)
            out["imerg_late"] = imerg.ingest_imerg(con)
        except Exception as e:
            out["imerg_late"] = f"skipped: {e}"
    out["match"] = match.match(con)
    yesterday = ((started + dt.timedelta(hours=5, minutes=30)).date() - dt.timedelta(days=1)).isoformat()
    out["quality"] = report.quality_report(con, yesterday)
    out["alerts_raised"] = report.drift(con)
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=db.REPO, capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = None
    con.execute("INSERT INTO ingestion_runs (job, started_utc, code_commit, summary_json) VALUES (?, ?, ?, ?)",
                ("verify", started.isoformat(timespec="seconds"), commit, json.dumps(out, default=str)))
    con.commit()
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
