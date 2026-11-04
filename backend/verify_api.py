"""The live record: archived forecasts as issued, matched to IMD station reports (research/verify).
Read-only access to the verification database; every response says which reference, window and archive class it uses,
and summaries carry the minimum-sample rule (docs/audit/N_operational_dashboard.md)."""
import datetime as dt
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

import nwp_advisory  # noqa: F401  (puts the repository root on sys.path for the research package)
from research.verify import db, report

router = APIRouter(prefix="/api/verify", tags=["verification"])
MATCH = ("exact", "TEMP_DAY_APPROX")
REFERENCES = ("ogimet", "era5", "imerg_late")  # IMD SYNOP stations; ERA5 reanalysis; IMERG Late satellite rain (never pooled)
ARCHIVE = ("as_issued", "backfilled")


def _con():
    if not db.DB.exists():
        raise HTTPException(404, "No verification database yet: run python -m research.verify")
    return db.connect_readonly()


def _yesterday():
    return ((dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date() - dt.timedelta(days=1)).isoformat()


@router.get("/status")
def status():
    con = _con()
    try:
        return report.status(con) | {"rules": report.RULES}
    finally:
        con.close()


@router.get("/daily")
def daily(location: str = "Palakkad", date: Optional[str] = None, reference: str = "ogimet"):
    if reference not in REFERENCES:
        raise HTTPException(400, f"reference one of {REFERENCES}")
    con = _con()
    try:
        return report.daily(con, location, date or _yesterday(), reference)
    finally:
        con.close()


@router.get("/summary")
def summary(variable: Optional[str] = None, model: Optional[str] = None, location: Optional[str] = None,
            lead: Optional[int] = Query(None, ge=1, le=8), lead_type: Optional[str] = Query(None, pattern="^(issue|init)$"),
            match_class: str = "exact", archive_class: str = "as_issued", group_by: str = "model_name,variable,lead_day",
            date_from: Optional[str] = None, date_to: Optional[str] = None, reference: str = "ogimet"):
    if match_class not in MATCH or archive_class not in ARCHIVE or reference not in REFERENCES:
        raise HTTPException(400, f"match_class one of {MATCH}, archive_class one of {ARCHIVE}")
    cols = tuple(g for g in group_by.split(",") if g in ("model_name", "variable", "lead_day", "location_id", "lead_type",
                                                          "accumulation_window", "served"))
    con = _con()
    try:
        return report.summary(con, group_by=cols or ("model_name",), variable=variable, model=model, location=location,
                              lead=lead, lead_type=lead_type, match_class=match_class, archive_class=archive_class,
                              date_from=date_from, date_to=date_to, reference=reference)
    finally:
        con.close()


@router.get("/compare")
def compare(a: str, b: str, variable: str, match_class: str = "exact", lead_type: Optional[str] = None,
            reference: str = "ogimet"):
    if match_class not in MATCH or reference not in REFERENCES:
        raise HTTPException(400, f"match_class one of {MATCH}, reference one of {REFERENCES}")
    con = _con()
    try:
        return report.compare(con, a, b, variable, match_class=match_class, lead_type=lead_type, reference=reference)
    finally:
        con.close()
