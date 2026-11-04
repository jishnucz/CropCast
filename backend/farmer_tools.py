"""Additional farmer tools: crop reports and a plain-language weather summary.

Pest scouting is in the farm planner (data/rice_practices.csv).

Crop water use (FAO-56 Kc x forecast ET0) is served by /api/water in app.py.

These endpoints help farmers and also collect data to improve the models.
"""
from datetime import date, datetime, timedelta
from typing import Optional
import json
from pathlib import Path

import threading
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/farmer", tags=["farmer"])

DATA_DIR = Path(__file__).parent.parent / "research" / "data"
CROP_LOG = DATA_DIR / "crop_reports.jsonl"
PRIVATE = ("farmer_name", "notes")  # stored for research follow-up, never returned by the public GET
WRITES_PER_HOUR = 30  # per device (IP): enough for real use, stops one sender flooding the nearby-rain reports
_writes, _writes_lock = {}, threading.Lock()


def _rate_limit(request: Request):
    ip = request.client.host if request.client else "?"
    now = time.time()
    with _writes_lock:
        recent = [t for t in _writes.get(ip, []) if now - t < 3600]
        if len(recent) >= WRITES_PER_HOUR:
            raise HTTPException(429, "Too many reports from this device in the last hour; please try later.")
        _writes[ip] = recent + [now]


class CropReport(BaseModel):
    """Farmer's crop status report - helps validate weather impacts."""
    location: str = Field(max_length=40)
    farmer_name: Optional[str] = Field(None, max_length=80)
    crop: str = Field("rice", max_length=30)
    variety: Optional[str] = Field(None, max_length=40)
    sowing_date: Optional[date] = None
    current_stage: Optional[str] = Field(None, max_length=30)
    observed_issue: Optional[str] = Field(None, max_length=40)  # "lodging", "heat_damage", "pest", "disease", ...
    yield_estimate: Optional[float] = Field(None, ge=0, le=15000)  # kg/hectare
    notes: Optional[str] = Field(None, max_length=500)


@router.post("/report-crop")
async def report_crop_status(report: CropReport, request: Request):
    """Farmers report crop status (and one-tap rain reports); used to check forecasts against real fields."""
    _rate_limit(request)
    import nwp_advisory
    if report.location not in nwp_advisory.locations():
        raise HTTPException(400, f"Unknown location: {report.location}")
    if report.sowing_date and report.sowing_date > date.today():
        raise HTTPException(400, "Sowing date is in the future")
    record = {
        "timestamp": datetime.now().isoformat(),
        "date": date.today().isoformat(),
        **report.model_dump(mode="json", exclude={"farmer_name"})  # a name is never stored next to a field report
    }

    # Append to log file
    DATA_DIR.mkdir(exist_ok=True)
    with open(CROP_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")

    return {
        "status": "success",
        "message": "Thank you for your report! നന്ദി!",
        "report_id": f"CR-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    }


@router.get("/crop-reports")
async def get_crop_reports(location: Optional[str] = None, days: int = 30):
    """Get recent crop reports (for research), without names or free-text notes."""
    if not CROP_LOG.exists():
        return []

    reports = []
    cutoff = (date.today() - timedelta(days=min(max(days, 1), 366))).isoformat()

    with open(CROP_LOG, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("date", "") >= cutoff and (location is None or r.get("location") == location):
                reports.append({k: v for k, v in r.items() if k not in PRIVATE})

    return reports


@router.get("/weather-summary")
async def get_simple_weather_summary(location: str):
    """
    Simple weather summary for farmers who want quick info.
    Returns easy-to-understand summary in English and Malayalam.
    """
    import nwp_advisory

    try:
        forecast = nwp_advisory.forecast(location=location)
    except:
        raise HTTPException(400, f"Unknown location: {location}")

    if not forecast.get("days"):
        raise HTTPException(500, "Could not fetch forecast")

    tomorrow = forecast["days"][0]
    tmax = tomorrow.get("quantiles", {}).get("tmax", {}).get("p50", 0)
    rain = tomorrow.get("quantiles", {}).get("precip", {}).get("p50", 0)
    heavy_rain_prob = tomorrow.get("hazards", {}).get("heavy_rain_64", 0) * 100
    heat_prob = tomorrow.get("hazards", {}).get("heat_35", 0) * 100

    # Simple summary
    if heavy_rain_prob > 30:
        weather = "കനത്ത മഴ സാധ്യത (Heavy rain likely)"
        action = "Secure crops, avoid field work"
        emoji = "🌧️"
    elif rain > 10:
        weather = "മഴ പ്രതീക്ഷിക്കുന്നു (Rain expected)"
        action = "Good for transplanting, avoid spraying"
        emoji = "🌦️"
    elif heat_prob > 50:
        weather = "ചൂട് കൂടുതൽ (Hot weather)"
        action = "Irrigate in evening, watch for heat stress"
        emoji = "🌡️"
    else:
        weather = "സാധാരണ കാലാവസ്ഥ (Normal weather)"
        action = "Good for all farm activities"
        emoji = "☀️"

    return {
        "location": location,
        "date": tomorrow["date"],
        "emoji": emoji,
        "summary": weather,
        "action": action,
        "details": {
            "max_temperature": f"{tmax:.0f}°C",
            "expected_rain": f"{rain:.0f}mm",
            "heavy_rain_chance": f"{heavy_rain_prob:.0f}%",
            "heat_chance": f"{heat_prob:.0f}%",
        },
        "next_6_days": [
            {
                "date": d["date"],
                "rain": d.get("quantiles", {}).get("precip", {}).get("p50", 0),
                "temp": d.get("quantiles", {}).get("tmax", {}).get("p50", 0),
            }
            for d in forecast.get("days", [])[:6]
        ]
    }


@router.get("/practices")
async def crop_practices(crop: str = "rice", stage: Optional[str] = None):
    """What to scout for: rice by stage, other crops their main pests and diseases (data/*practices.csv)."""
    import ai_agent
    if crop not in ai_agent.CROPS:
        raise HTTPException(400, f"crop must be one of {ai_agent.CROPS}")
    P = ai_agent.PRACTICES
    rows = ai_agent.stage_watch(stage) if crop == "rice" and stage else         [r for r in P[P.crop == crop].itertuples() if r.kind in ("pest", "disease")]
    return [{"id": r.id, "kind": r.kind, "title": r.title, "summary": r.text.split(". ")[0] + ".", "text": r.text,
             "source": r.source} for r in rows]


@router.get("/guide")
async def crop_guide(crop: str = "rice"):
    """Everything sourced the app knows about a crop: every practice card (pests, diseases, disorders, practices) and
    the weather rules that trigger advice ("when this weather comes, do this"), with their sources."""
    import ai_agent
    import nwp_advisory
    if crop not in ai_agent.CROPS:
        raise HTTPException(400, f"crop must be one of {ai_agent.CROPS}")
    P = ai_agent.PRACTICES
    cards = [{"id": r.id, "kind": r.kind, "title": r.title, "text": r.text, "source": r.source,
              "stages": [s for s in str(r.stages).split(";") if s and s != "nan"]} for r in P[P.crop == crop].itertuples()]
    rules = nwp_advisory._load()["advice"]
    rules = rules[rules.crop == crop]
    return {"crop": crop, "cards": cards,
            "weather_rules": [{"stage": r.stage, "hazard": r.hazard, "advice": r.advice, "advice_ml": r.advice_ml,
                               "source": r.source} for r in rules.itertuples()]}


@router.get("/site")
def field_site_info(lat: float, lon: float):
    """What the map knows about a marked field: terrain, soil (SoilGrids), water and rock nearby (OpenStreetMap)."""
    import field_site
    import nwp_advisory
    b = nwp_advisory.DISTRICT_BOUNDS
    if not (b["lat"][0] <= lat <= b["lat"][1] and b["lon"][0] <= lon <= b["lon"][1]):
        raise HTTPException(400, "The field must be inside the area CropCast covers (Palakkad district and the Coimbatore side).")
    out = field_site.site(round(lat, 4), round(lon, 4))
    out["region"] = region_of(lat, lon)
    return out


def region_of(lat=None, lon=None, location=None):
    """'TN' for fields whose nearest forecast location is Coimbatore (Tamil Nadu practices), else 'KL' (Kerala)."""
    import nwp_advisory
    if location is None and lat is not None:
        location, _ = nwp_advisory.nearest(lat, lon)
    return "TN" if location == "Coimbatore" else "KL"


# Rice fertiliser by state and variety duration (kg/ha N:P2O5:K2O), with the split timing each source gives
RICE_DOSE = {
    ("KL", "short"): {"npk": (70, 35, 35), "splits": ["at planting", "at panicle initiation"],
                      "source": "Kerala Agricultural University, Package of Practices (via KAU Communication Centre, Mannuthy): "
                                "short-duration (under 120 days) wetland rice"},
    ("KL", "medium"): {"npk": (90, 45, 45), "splits": ["at planting", "at active tillering", "at panicle initiation"],
                       "source": "Kerala Agricultural University, Package of Practices (via KAU Communication Centre, Mannuthy): "
                                 "medium-duration (120-140 days) wetland rice"},
    ("TN", "short"): {"npk": (150, 50, 50), "splits": ["basal", "at tillering", "at panicle initiation", "at heading"],
                      "source": "TNAU Agritech Portal, transplanted rice nutrient management: blanket recommendation, "
                                "short-duration varieties, Coimbatore tract (N and K in four equal splits)"},
    ("TN", "medium"): {"npk": (150, 50, 50), "splits": ["basal", "at tillering", "at panicle initiation", "at heading"],
                       "source": "TNAU Agritech Portal, transplanted rice nutrient management: blanket recommendation, "
                                 "medium and long duration varieties (N and K in four equal splits)"},
}


@router.get("/fertiliser")
def fertiliser(crop: str = "rice", variety_days: Optional[int] = None, location: Optional[str] = None,
               lat: Optional[float] = None, lon: Optional[float] = None):
    """The sourced blanket fertiliser dose for the field's state and rice duration (a soil test card overrides it).
    Other crops: the sourced nutrient card only, never a computed dose."""
    import ai_agent
    region = region_of(lat, lon, location)
    if crop != "rice":
        P = ai_agent.PRACTICES
        cards = P[(P.crop == crop) & (P.kind == "nutrient")]
        return {"crop": crop, "region": region, "dose": None,
                "cards": [{"title": r.title, "text": r.text, "source": r.source} for r in cards.itertuples()]}
    duration = "short" if (variety_days or 110) < 120 else "medium"
    d = RICE_DOSE[(region, duration)]
    return {"crop": "rice", "region": region, "duration": duration, "variety_days": variety_days or 110,
            "n": d["npk"][0], "p2o5": d["npk"][1], "k2o": d["npk"][2], "splits": d["splits"], "source": d["source"],
            "note": "Blanket recommendation; follow your soil test card if you have one. Acidic soils need lime first."}


class PushSubscription(BaseModel):
    endpoint: str = Field(max_length=1000, pattern=r"^https://")
    keys: dict


class PushField(BaseModel):
    location: Optional[str] = Field(None, max_length=40)
    lat: Optional[float] = None
    lon: Optional[float] = None
    crop: str = Field("rice", max_length=30)
    season: Optional[str] = Field(None, max_length=20)
    sowing_date: Optional[date] = None
    variety_days: Optional[int] = Field(None, ge=90, le=160)
    stage: Optional[str] = Field(None, max_length=20)


class PushRequest(BaseModel):
    subscription: PushSubscription
    field: PushField
    lang: str = Field("en", max_length=5)


@router.get("/push/key")
def push_key():
    """The public key a browser needs to subscribe to morning alerts."""
    import push
    return {"key": push.public_key()}


@router.post("/push/subscribe")
def push_subscribe(req: PushRequest, request: Request):
    """Morning alerts for this browser and field (only when there is something to act on)."""
    _rate_limit(request)
    import nwp_advisory
    import push
    f = req.field
    if f.lat is not None or f.lon is not None:
        b = nwp_advisory.DISTRICT_BOUNDS
        if f.lat is None or f.lon is None or not (b["lat"][0] <= f.lat <= b["lat"][1] and b["lon"][0] <= f.lon <= b["lon"][1]):
            raise HTTPException(400, "The field must be inside the area CropCast covers")
    elif f.location not in nwp_advisory.locations():
        raise HTTPException(400, f"Unknown location: {f.location}")
    if f.crop not in nwp_advisory.CROPS:
        raise HTTPException(400, f"crop must be one of {nwp_advisory.CROPS}")
    k = req.subscription.keys
    if not (isinstance(k.get("p256dh"), str) and isinstance(k.get("auth"), str) and len(k["p256dh"]) < 200 and len(k["auth"]) < 100):
        raise HTTPException(400, "Invalid subscription keys")
    push.subscribe({"endpoint": req.subscription.endpoint, "keys": {"p256dh": k["p256dh"], "auth": k["auth"]}},
                   f.model_dump(mode="json"), req.lang)
    return {"status": "subscribed"}


@router.post("/push/unsubscribe")
def push_unsubscribe(sub: PushSubscription):
    import push
    return {"removed": push.unsubscribe(sub.endpoint)}


FEEDBACK_LOG = DATA_DIR / "feedback.jsonl"


class Feedback(BaseModel):
    """'Was this useful?' on advice: anonymous, for the farmer study (no name, no device id)."""
    item: str = Field(max_length=40)          # e.g. today_plan, advisor_answer
    useful: bool
    location: Optional[str] = Field(None, max_length=40)
    crop: Optional[str] = Field(None, max_length=30)
    lang: Optional[str] = Field(None, max_length=5)
    context: Optional[str] = Field(None, max_length=200)  # what was shown (e.g. the kinds of advice), never free text


@router.post("/feedback")
async def feedback(fb: Feedback, request: Request):
    _rate_limit(request)
    DATA_DIR.mkdir(exist_ok=True)
    with open(FEEDBACK_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"timestamp": datetime.now().isoformat(timespec="seconds"), **fb.model_dump()}) + "\n")
    return {"status": "ok"}


LOSS_LOG = DATA_DIR / "loss_reports.jsonl"
CAUSES = ("heavy_rain", "flood", "drought", "wind", "pest", "disease", "other")


class LossReport(BaseModel):
    """Crop damage record for insurance intimation (PMFBY asks for it within 72 hours of the loss)."""
    location: str = Field(max_length=40)
    crop: str = Field("rice", max_length=30)
    cause: str = Field(max_length=20)
    date_noticed: date
    area_ha: Optional[float] = Field(None, gt=0, le=1000)
    share_lost_pct: Optional[float] = Field(None, ge=0, le=100)
    farmer_name: Optional[str] = Field(None, max_length=80)
    notes: Optional[str] = Field(None, max_length=500)


def _weather_evidence(lat, lon, day):
    """Model-estimated daily rain, highest temperature and strongest wind for the 4 days up to the loss date."""
    import requests
    start = (day - timedelta(days=3)).isoformat()
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=20, params=dict(
        latitude=lat, longitude=lon, timezone="Asia/Kolkata", start_date=start, end_date=day.isoformat(),
        daily="precipitation_sum,temperature_2m_max,wind_speed_10m_max", models="best_match"))
    r.raise_for_status()
    d = r.json()["daily"]
    return [{"date": t, "rain_mm": p, "tmax": tx, "wind_max_kmh": w}
            for t, p, tx, w in zip(d["time"], d["precipitation_sum"], d["temperature_2m_max"], d["wind_speed_10m_max"])]


@router.post("/loss-report")
async def loss_report(rep: LossReport, request: Request):
    """Store a crop-loss record and return it with weather evidence and the insurance steps, ready to share."""
    _rate_limit(request)
    import nwp_advisory
    if rep.location not in nwp_advisory.locations():
        raise HTTPException(400, f"Unknown location: {rep.location}")
    if rep.cause not in CAUSES:
        raise HTTPException(400, f"cause must be one of {CAUSES}")
    today = date.today()
    if rep.date_noticed > today or rep.date_noticed < today - timedelta(days=60):
        raise HTTPException(400, "Date must be within the last 60 days")
    loc = nwp_advisory._load()["locs"].loc[rep.location]
    try:
        evidence = _weather_evidence(float(loc.latitude), float(loc.longitude), rep.date_noticed)
    except Exception:
        evidence = []  # the record is still worth saving without it
    hours_left = 72 - (datetime.now() - datetime.combine(rep.date_noticed, datetime.min.time())).total_seconds() / 3600
    record = {"timestamp": datetime.now().isoformat(), "report_id": f"LR-{datetime.now():%Y%m%d%H%M%S}",
              **rep.model_dump(mode="json"), "weather_evidence": evidence}
    DATA_DIR.mkdir(exist_ok=True)
    with open(LOSS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    wettest = max(evidence, key=lambda e: e["rain_mm"] or 0) if evidence else None
    return {
        "report_id": record["report_id"],
        "hours_left_to_intimate": max(0, round(hours_left)),
        "weather_evidence": evidence,
        "evidence_note": "Weather-model estimates for the field location (Open-Meteo), not official observations.",
        "wettest_day": wettest,
        "insurance_steps": [
            "Tell the insurer within 72 hours of the loss: call the PMFBY helpline 14447, use the Crop Insurance app, or inform your bank or Krishi Bhavan.",
            "Keep photos of the damaged crop with the date, and do not clear the field before the assessment.",
            "Kerala State Crop Insurance: apply through the AIMS portal (aims.kerala.gov.in) or your Krishi Bhavan.",
        ],
    }
