"""CropCast API: post-processed hazard forecasts, crop planner data, leaf check and advisory agent."""
import datetime as dt
import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# before auth reads JWT_SECRET; variables already set in the environment win over the file
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

import auth  # noqa: E402
import crop_classifier
import nwp_advisory
from farmer_tools import router as farmer_router
from verify_api import router as verify_router

# Windows consoles default to cp1252; modules log emoji, which would otherwise raise UnicodeEncodeError
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

RESULTS_FILE = Path(__file__).parent.parent / "research" / "results" / "metrics.json"

app = FastAPI(
    title="Palakkad Crop-Weather Advisory",
    description="Post-processed GFS/ECMWF/ICON forecasts -> crop-stage hazard probabilities for Palakkad rice. "
                "Verification results: research/results/metrics.json",
    version="3.0.0",
)

FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"
FRONTEND_INDEX = FRONTEND_DIST / "index.html"

if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="frontend-assets")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:5174").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include farmer tools router
app.include_router(farmer_router)
app.include_router(verify_router)


@app.get("/")
def home():
    if FRONTEND_INDEX.exists():
        return FileResponse(str(FRONTEND_INDEX))
    return {"message": "Backend running. Frontend build not found.", "hint": "Run: cd frontend && npm run build"}


# ── Crop-weather hazard forecast (research pipeline: research/) ──────────────

@app.get("/api/locations")
def forecast_locations(detail: bool = False):
    """Forecast locations; with detail=true also their coordinates (used to centre the field map)."""
    if not detail:
        return nwp_advisory.locations()
    locs = nwp_advisory._load()["locs"]
    return [{"name": n, "latitude": float(locs.loc[n].latitude), "longitude": float(locs.loc[n].longitude)} for n in nwp_advisory.locations()]


@app.get("/api/forecast/district")
def forecast_district(season: str | None = None):
    """All verified locations at once: peak hazard probabilities and daily medians, for the district map."""
    return nwp_advisory.district_overview(season)


@app.get("/api/forecast/point")
def forecast_point(lat: float, lon: float, season: str | None = None, sowing_date: dt.date | None = None,
                   crop: str = "rice", variety_days: int | None = None, stage: str | None = None):
    """Any point in Palakkad district: its own NWP forecasts, post-processed; reports the nearest verified location."""
    try:
        return nwp_advisory.forecast(None, season, sowing_date, lat=lat, lon=lon, crop=crop, variety_days=variety_days,
                                     stage=stage)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")


@app.get("/api/calendar")
def rice_calendar(season: str = "Virippu"):
    """Rice stage calendar (days from sowing) for Virippu, Mundakan or Puncha."""
    if season not in nwp_advisory.SOW_DOY:
        raise HTTPException(400, f"season must be one of {list(nwp_advisory.SOW_DOY)}")
    return {"season": season, "default_sowing_doy": nwp_advisory.SOW_DOY[season], "stages": nwp_advisory.calendar(season)}


@app.get("/api/water")
def water(location: str | None = None, season: str | None = None, sowing_date: dt.date | None = None,
          lat: float | None = None, lon: float | None = None, crop: str = "rice", variety_days: int | None = None,
          stage: str | None = None, perc_mm: float | None = None):
    """Crop water use (FAO-56 Kc x ET0, plus seepage for flooded rice) against forecast rain for days 1-6."""
    try:
        return nwp_advisory.water_balance(location, season, sowing_date, lat, lon, crop, variety_days, stage, perc_mm)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")


@app.get("/api/forecast/{location}")
def forecast(location: str, season: str | None = None, sowing_date: dt.date | None = None, crop: str = "rice",
             variety_days: int | None = None, stage: str | None = None):
    """Days 1-6: post-processed quantiles, hazard probabilities, field-work windows and crop advice. `stage` is the
    rice stage the farmer sees in the field; it overrides the calendar for these six days."""
    try:
        return nwp_advisory.forecast(location, season, sowing_date, crop=crop, variety_days=variety_days, stage=stage)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except KeyError as e:
        raise HTTPException(404, str(e))
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")


@app.get("/api/research/results")
def research_results():
    """Cross-validated verification metrics written by `python -m research.evaluate`."""
    if not RESULTS_FILE.exists():
        raise HTTPException(404, "Run `python -m research.evaluate` to produce results")
    res = json.loads(RESULTS_FILE.read_text(encoding="utf-8"), parse_constant=lambda _: None)  # NaN -> null
    # what the app actually serves (the rain method is chosen against IMD gauge rain, so it can differ from best_method)
    meta = json.loads((nwp_advisory.MODELS_DIR / "meta.json").read_text(encoding="utf-8"))
    res["in_use"] = meta.get("deployed", {})
    res["rain_target"] = meta.get("rain_target", "ERA5")
    return res


@app.get("/api/research/rain-truth")
def research_rain_truth():
    """ERA5-trained vs IMD-gauge-trained rain models, scored against the station, IMD and ERA5 (research.rain_truth)."""
    f = RESULTS_FILE.parent / "rain_truth.json"
    if not f.exists():
        raise HTTPException(404, "Run `python -m research.rain_truth` to produce these results")
    return json.loads(f.read_text(encoding="utf-8"), parse_constant=lambda _: None)


@app.get("/api/research/paper-tables")
def research_paper_tables():
    """Official IMD forecast vs ours, point recalibration, decision value (research.paper_tables)."""
    f = RESULTS_FILE.parent / "paper_tables.json"
    if not f.exists():
        raise HTTPException(404, "Run `python -m research.paper_tables` to produce these results")
    return json.loads(f.read_text(encoding="utf-8"), parse_constant=lambda _: None)


@app.get("/api/research/served")
def research_served():
    """Out-of-sample verification of the forecast the app serves (research/served.py), with which variables are
    calibrated at the stations."""
    f = RESULTS_FILE.parent / "served.json"
    if not f.exists():
        raise HTTPException(404, "Run python -m research.served first")
    return {**json.loads(f.read_text(encoding="utf-8")), "calibration": nwp_advisory._load()["meta"].get("calibration", {})}


@app.get("/api/research/track-record")
def research_track_record():
    """How the field-work decisions verified at the IMD stations (cost-loss rule, research/served.py)."""
    f = RESULTS_FILE.parent / "served.json"
    if not f.exists():
        raise HTTPException(404, "Run python -m research.served first")
    return json.loads(f.read_text(encoding="utf-8"))["variables"]["precip"].get("decisions") or {}


@app.get("/api/research/live")
def research_live():
    """Prospective verification of forecasts logged when issued (research.monitor)."""
    f = RESULTS_FILE.parent / "live_verification.json"
    if not f.exists():
        raise HTTPException(404, "No live forecasts verified yet")
    return json.loads(f.read_text(encoding="utf-8"), parse_constant=lambda _: None)


@app.get("/api/research/experiments")
def research_experiments():
    """Follow-up experiments (direct hazard models, MOS+QRNN combination) written by `python -m research.experiments`."""
    f = RESULTS_FILE.parent / "experiments.json"
    if not f.exists():
        raise HTTPException(404, "Run `python -m research.experiments` to produce these results")
    return json.loads(f.read_text(encoding="utf-8"), parse_constant=lambda _: None)


@app.get("/api/health")
def health_check():
    return {"status": "healthy", "version": app.version, "results_available": RESULTS_FILE.exists(),
            "image_model_ready": crop_classifier.blip_model is not None,
            "disease_model_ready": crop_classifier.disease_model is not None}


MAX_IMAGE_BYTES, MAX_VIDEO_BYTES = 8 * 1024 * 1024, 30 * 1024 * 1024


async def _read_limited(file: UploadFile, limit: int) -> bytes:
    """Read an upload, refusing anything larger than `limit` without holding more than limit+1 bytes in memory."""
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File too large (limit {limit // (1024 * 1024)} MB). Take a smaller photo or a shorter video.")
    return data


@app.post("/classify-crop")
async def classify_crop(file: UploadFile = File(...)):
    """Classify crop from uploaded image"""
    file_content = await _read_limited(file, MAX_IMAGE_BYTES)
    try:
        return crop_classifier.classify_crop_from_image(file_content)
    except Exception:
        import traceback
        print(traceback.format_exc())
        return {"success": False, "error": "The photo could not be checked. Please try another photo.", "crop": None,
                "confidence": 0}


@app.post("/api/analyze-video")
async def analyze_video(file: UploadFile = File(...)):
    """
    🎬 Analyze video for crop health detection
    Extracts frames and performs multi-frame analysis
    """
    content = await _read_limited(file, MAX_VIDEO_BYTES)
    try:
        import tempfile
        import cv2
        import os

        with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as tmp:
            tmp.write(content)
            tmp_path = tmp.name
        
        # Extract frames
        cap = cv2.VideoCapture(tmp_path)
        frames_analyzed = []
        frame_count = 0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        # Analyze every 30th frame (approx 1 per second at 30fps)
        sample_interval = max(1, total_frames // 5)  # Get ~5 frames
        
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            if frame_count % sample_interval == 0:
                # Convert frame to bytes for analysis
                _, buffer = cv2.imencode('.jpg', frame)
                frame_bytes = buffer.tobytes()
                
                # Analyze frame
                result = crop_classifier.classify_crop_from_image(frame_bytes)
                if result.get("success"):
                    frames_analyzed.append({"frame": frame_count, "caption": result.get("caption"),
                                            "disease": result.get("disease")})

            frame_count += 1
            if len(frames_analyzed) >= 5:  # Max 5 frames
                break
        
        cap.release()
        os.unlink(tmp_path)
        
        # Aggregate: a verdict counts only when at least two frames give the same confident answer
        if frames_analyzed:
            good = [f["disease"] for f in frames_analyzed if f["disease"] and f["disease"]["status"] in ("healthy", "disease")]
            labels = [(d["status"], d["disease"]) for d in good]
            top = max(set(labels), key=labels.count) if labels else None
            if top and labels.count(top) >= 2:
                disease = max((d for d in good if (d["status"], d["disease"]) == top), key=lambda d: d["confidence"])
                disease = {**disease, "frames_agreeing": labels.count(top), "frames_with_leaf": len(good)}
            else:
                first = next((f["disease"] for f in frames_analyzed if f["disease"]), None) or {}
                disease = {**first, "status": first.get("status") if not good else "uncertain",
                           "verdict": first.get("verdict") if not good else
                           "The frames do not agree. Hold the camera still on one leaf, in daylight, and try again.",
                           "frames_agreeing": 0, "frames_with_leaf": len(good)}
            ok = disease.get("status") in ("healthy", "disease")
            return {
                "success": True,
                "crop": "Rice" if ok else "Unknown",
                "health": {"status": disease.get("status"), "issues": [disease["disease"]] if disease.get("status") == "disease" else []},
                "disease": disease,
                "caption": next((f["caption"] for f in frames_analyzed if f["caption"]), None),
                "confidence": disease.get("confidence") if ok else None,
                "frames_analyzed": len(frames_analyzed),
                "total_frames": total_frames,
                "frame_results": frames_analyzed,
                "analysis_type": "video"
            }
        else:
            return {
                "success": False,
                "error": "Could not analyze video frames",
                "crop": None,
                "confidence": 0
            }
            
    except Exception:
        import traceback
        print(traceback.format_exc())
        return {"success": False, "error": "The video could not be checked. Please try a short, steady clip of one leaf.",
                "crop": None, "confidence": 0}


def _keep_district_warm():
    """Recompute the district overview every 20 minutes (its cache lasts 15, the NWP cache 30), so the map opens
    without waiting for 14 forecasts; one failure never stops the loop."""
    import threading
    import time

    def loop():
        while True:
            try:
                for season in (None, "Virippu", "Mundakan", "Puncha"):  # the NWP downloads are shared; later seasons are cheap
                    nwp_advisory.district_overview(season, log_source=None)  # warm-up: not logged as a forecast
            except Exception as e:
                print(f"district warm-up skipped: {type(e).__name__}")
            time.sleep(20 * 60)
    if os.getenv("CROPCAST_WARM", "1") != "0":
        threading.Thread(target=loop, daemon=True, name="district-warm").start()


@app.on_event("startup")
def startup_event():
    """Load the image models in the background so the forecast API is available immediately, and keep the forecast
    cache for every location warm so page views do not wait on Open-Meteo."""
    import threading
    threading.Thread(target=crop_classifier.initialize, daemon=True).start()
    _keep_district_warm()
    # Initialize auth module (MongoDB connection)
    try:
        auth.get_db()
        print("MongoDB connected successfully")
    except Exception as e:
        print(f"Warning: MongoDB connection failed: {e}")


# ─────────────────────────────────────────────────────────
# Authentication Routes
# ─────────────────────────────────────────────────────────

@app.post("/auth/register")
async def register(request: Request):
    """Register a new user"""
    try:
        data = await request.json()
        user = auth.UserRegister(**data)
        result = auth.register_user(user)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Registration failed: {str(e)}")


@app.post("/auth/login")
async def login(request: Request):
    """Login a user"""
    try:
        data = await request.json()
        credentials = auth.UserLogin(**data)
        result = auth.login_user(credentials)
        return result
    except PermissionError as e:
        raise HTTPException(status_code=429, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Login failed: {str(e)}")


@app.post("/auth/verify")
async def verify(request: Request):
    """Verify a JWT token"""
    try:
        data = await request.json()
        token = data.get("token", "")
        result = auth.verify_token(token)
        if not result.get("valid"):
            raise HTTPException(status_code=401, detail=result.get("error", "Invalid token"))
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Token verification failed: {str(e)}")


@app.get("/auth/user/{user_id}")
async def get_user(user_id: str, request: Request):
    """Get your own profile: needs your login token (Authorization: Bearer ...); no one can read another user's."""
    header = request.headers.get("authorization", "")
    tok = auth.verify_token(header[7:]) if header.lower().startswith("bearer ") else {"valid": False}
    if not tok.get("valid") or tok.get("user_id") != user_id:
        raise HTTPException(status_code=401, detail="Sign in to see your own profile")
    try:
        user = auth.get_user_by_id(user_id)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get user: {str(e)}")


# ── Advisory agent: keyword-routed agents over the local knowledge base plus live forecast data ──

import re

import ai_agent

# pictographs, dingbats, variation selectors, joiners and the U+FFFD left behind by mis-encoded emoji
_EMOJI = re.compile("[\U0001F000-\U0001FAFF⌀-⏿☀-➿⬀-⯿️‍�]+")


def _plain(x):
    """Remove emoji from agent output (recursively) and tidy the spaces they leave behind."""
    if isinstance(x, str):
        x = _EMOJI.sub("", x.encode("utf-16", "surrogatepass").decode("utf-16", "replace"))
        return re.sub(r"[ \t]{2,}", " ", re.sub(r"(?m)^[ \t]+", "", _EMOJI.sub("", x))).strip()
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_plain(v) for v in x]
    return x


class AIAgentQuery(BaseModel):
    query: str = Field(min_length=1, max_length=1000)  # bounds the cost of a paid model call
    context: dict = None

@app.post("/api/ai-agent/query")
def ai_agent_query(request: AIAgentQuery, req: Request):
    """Natural-language advisory: routes the question to a crop-health, irrigation, weather or general agent,
    retrieves from the local knowledge base and cites live forecast data where used."""
    ctx = request.context or {}
    import advisor_llm
    try:  # AI model first (Gemini or Claude, with the app's verified data as tools); rule-based advisor otherwise
        ai = advisor_llm.answer(request.query, ctx, ctx.get("lang") or "en", req.client.host if req.client else "?")
        if ai:
            return {"success": True, **ai}
    except Exception as e:
        print(f"AI advisor unavailable, using the rule-based advisor: {type(e).__name__}: {str(e)[:200]}")
    try:
        result = _plain(ai_agent.query_agent(request.query, ctx))
        import advisor_guard
        lang = advisor_guard.lang_of(request.query, ctx.get("lang"))
        if lang in advisor_guard.NOTE and not result["answer"].startswith(advisor_guard.NOTE[lang]):
            result["answer"] = advisor_guard.NOTE[lang] + "\n\n" + result["answer"]  # rule answers are en/ml only
        # why the AI model did not answer (no_key, busy, limit, unsafe, error), so the app can say so
        return {"success": True, **result, "ai_note": advisor_llm.unavailable_reason()}
    except Exception as e:
        import traceback
        print(f"AI Agent error: {traceback.format_exc()}")
        return {
            "success": False,
            "error": str(e),
            "answer": "I'm having trouble processing your question. Please try again.",
            "agent_type": "error",
            "confidence": 0,
            "reasoning_steps": [],
            "citations": [],
            "recommendations": [],
            "follow_up_questions": ["What crops are you growing?", "What is your current soil moisture?"]
        }


@app.get("/api/ai-agent/health")
async def ai_agent_health():
    """Check AI agent status"""
    try:
        coordinator = ai_agent.get_coordinator()
        return {
            "status": "healthy",
            "knowledge_base_docs": len(coordinator.kb.documents),
            "agents": ["crop_health", "irrigation", "weather", "general"],
            "capabilities": [
                "Natural language understanding",
                "Chain-of-thought reasoning",
                "Knowledge retrieval",
                "ML model integration",
                "Citation tracking"
            ]
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }


@app.get("/api/weather/current/{location}")
def get_current_weather(location: str):
    """Current conditions from Open-Meteo for the AI agent context."""
    if location not in nwp_advisory.locations():
        raise HTTPException(404, f"unknown location {location!r}")
    try:
        return {"success": True, **nwp_advisory.current(location)}
    except requests.RequestException as e:
        return {"success": False, "location": location, "error": str(e)}


@app.get("/api/weather/recent")
def weather_recent(location: str | None = None, lat: float | None = None, lon: float | None = None, days: int = 30):
    """Rain measured over the last `days` at the nearest IMD synoptic station (within 20 km), or null."""
    if not 1 <= days <= 60:
        raise HTTPException(400, "days must be 1-60")
    if lat is None or lon is None:
        if location not in nwp_advisory.locations():
            raise HTTPException(404, f"unknown location {location!r}")
        loc = nwp_advisory._load()["locs"].loc[location]
        lat, lon = float(loc.latitude), float(loc.longitude)
    try:
        return {"recent": nwp_advisory.recent_rain(lat, lon, n=days)}
    except Exception as e:  # station file missing: say so rather than fail the page
        return {"recent": None, "error": str(e)[:120]}


@app.get("/api/weather/hourly")
def get_hourly_weather(location: str | None = None, lat: float | None = None, lon: float | None = None):
    """Next 24 hours (rain amount and chance, temperature, humidity, wind), uncorrected model output."""
    if lat is None or lon is None:
        if location not in nwp_advisory.locations():
            raise HTTPException(404, f"unknown location {location!r}")
    else:
        b = nwp_advisory.DISTRICT_BOUNDS
        if not (b["lat"][0] <= lat <= b["lat"][1] and b["lon"][0] <= lon <= b["lon"][1]):
            raise HTTPException(400, "point is outside Palakkad district")
    try:
        return nwp_advisory.hourly(location, lat, lon)
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")
