"""CropCast API: post-processed hazard forecasts, crop planner data, leaf check and advisory agent."""
import json
import os
import sys
from pathlib import Path

import requests
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import auth
import crop_classifier
import nwp_advisory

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


@app.get("/")
def home():
    if FRONTEND_INDEX.exists():
        return FileResponse(str(FRONTEND_INDEX))
    return {"message": "Backend running. Frontend build not found.", "hint": "Run: cd frontend && npm run build"}


# ── Crop-weather hazard forecast (research pipeline: research/) ──────────────

@app.get("/api/locations")
def forecast_locations():
    return nwp_advisory.locations()


@app.get("/api/forecast/district")
def forecast_district(season: str | None = None):
    """All verified locations at once: peak hazard probabilities and daily medians, for the district map."""
    return nwp_advisory.district_overview(season)


@app.get("/api/forecast/point")
def forecast_point(lat: float, lon: float, season: str | None = None, sowing_date: str | None = None):
    """Any point in Palakkad district: its own NWP forecasts, post-processed; reports the nearest verified location."""
    try:
        return nwp_advisory.forecast(None, season, sowing_date, lat=lat, lon=lon)
    except KeyError as e:
        raise HTTPException(400, str(e))
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")


@app.get("/api/calendar")
def rice_calendar(season: str = "Virippu"):
    """Rice stage calendar (days from sowing) for Virippu or Mundakan."""
    if season not in nwp_advisory.SOW_DOY:
        raise HTTPException(400, f"season must be one of {list(nwp_advisory.SOW_DOY)}")
    return {"season": season, "default_sowing_doy": nwp_advisory.SOW_DOY[season], "stages": nwp_advisory.calendar(season)}


@app.get("/api/water")
def water(location: str | None = None, season: str | None = None, sowing_date: str | None = None,
          lat: float | None = None, lon: float | None = None):
    """Crop water use (FAO-56 Kc x ET0) against forecast rain for days 1-6."""
    try:
        return nwp_advisory.water_balance(location, season, sowing_date, lat, lon)
    except KeyError as e:
        raise HTTPException(400, str(e))
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")


@app.get("/api/forecast/{location}")
def forecast(location: str, season: str | None = None, sowing_date: str | None = None):
    """Days 1-6: post-processed quantiles, hazard probabilities and rice-stage advice."""
    try:
        return nwp_advisory.forecast(location, season, sowing_date)
    except KeyError as e:
        raise HTTPException(404, str(e))
    except requests.RequestException as e:
        raise HTTPException(502, f"Forecast provider unavailable: {e}")


@app.get("/api/research/results")
def research_results():
    """Cross-validated verification metrics written by `python -m research.evaluate`."""
    if not RESULTS_FILE.exists():
        raise HTTPException(404, "Run `python -m research.evaluate` to produce results")
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8"), parse_constant=lambda _: None)  # NaN -> null; strict JSON cannot carry NaN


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


@app.post("/classify-crop")
async def classify_crop(file: UploadFile = File(...)):
    """Classify crop from uploaded image"""
    try:
        file_content = await file.read()
        result = crop_classifier.classify_crop_from_image(file_content)
        return result
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return {
            "success": False,
            "error": str(e),
            "crop": None,
            "confidence": 0
        }


@app.post("/api/analyze-video")
async def analyze_video(file: UploadFile = File(...)):
    """
    🎬 Analyze video for crop health detection
    Extracts frames and performs multi-frame analysis
    """
    try:
        import tempfile
        import cv2
        import os
        
        # Save video temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as tmp:
            content = await file.read()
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
                    health = result.get("health") or {}
                    frames_analyzed.append({
                        "frame": frame_count,
                        "crop": result.get("crop"),
                        "health": health.get("status"),
                        "health_score": health.get("score", 0),
                        "confidence": result.get("confidence"),
                        "issues": health.get("issues", []),
                        "caption": result.get("caption"),
                        "disease": result.get("disease"),
                    })
            
            frame_count += 1
            if len(frames_analyzed) >= 5:  # Max 5 frames
                break
        
        cap.release()
        os.unlink(tmp_path)
        
        # Aggregate results
        if frames_analyzed:
            avg_health = sum(f["health_score"] for f in frames_analyzed) / len(frames_analyzed)
            all_issues = []
            for f in frames_analyzed:
                all_issues.extend(f["issues"])
            unique_issues = list(set(all_issues))
            
            # Determine consensus crop and health
            crops = [f["crop"] for f in frames_analyzed if f["crop"]]
            health_statuses = [f["health"] for f in frames_analyzed if f["health"]]
            
            consensus_crop = max(set(crops), key=crops.count) if crops else "Unknown"
            consensus_health = max(set(health_statuses), key=health_statuses.count) if health_statuses else "Unknown"

            # disease consensus: the most frequent top label across frames; report the clearest frame for that label
            diseases = [f["disease"] for f in frames_analyzed if f["disease"] and not f["disease"].get("verdict")]
            disease = None
            if diseases:
                key = lambda d: (d["crop"], d["disease"])
                labels = [key(d) for d in diseases]
                top = max(set(labels), key=labels.count)
                disease = max((d for d in diseases if key(d) == top), key=lambda d: d["confidence"])
                disease = {**disease, "frames_agreeing": labels.count(top), "frames_with_leaf": len(diseases)}
            elif any(f["disease"] for f in frames_analyzed):
                disease = next(f["disease"] for f in frames_analyzed if f["disease"])

            return {
                "success": True,
                "crop": consensus_crop,
                "health": {"status": consensus_health, "score": int(avg_health), "issues": unique_issues[:5]},
                "disease": disease,
                "caption": next((f["caption"] for f in frames_analyzed if f["caption"]), None),
                "confidence": (lambda c: sum(c) / len(c) if c else None)([f["confidence"] for f in frames_analyzed if f["confidence"] is not None]),
                "frames_analyzed": len(frames_analyzed),
                "total_frames": total_frames,
                "health_details": {
                    "score": int(avg_health),
                    "issues": unique_issues[:5]
                },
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
            
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return {
            "success": False,
            "error": str(e),
            "crop": None,
            "confidence": 0
        }


@app.on_event("startup")
def startup_event():
    """Load the image models in the background so the forecast API is available immediately."""
    import threading
    threading.Thread(target=crop_classifier.initialize, daemon=True).start()
    # warm the forecast cache for every location so the first page views do not wait on Open-Meteo
    threading.Thread(target=lambda: nwp_advisory.district_overview("Mundakan"), daemon=True).start()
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
async def get_user(user_id: str):
    """Get user profile by ID"""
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
    query: str
    context: dict = None

@app.post("/api/ai-agent/query")
async def ai_agent_query(request: AIAgentQuery):
    """Natural-language advisory: routes the question to a crop-health, irrigation, weather or general agent,
    retrieves from the local knowledge base and cites live forecast data where used."""
    try:
        result = _plain(ai_agent.query_agent(request.query, request.context))
        return {
            "success": True,
            **result
        }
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
