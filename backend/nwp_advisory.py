"""Live crop-stage weather-hazard advisory from post-processed GFS / ECMWF / ICON forecasts.

Models are trained by `python -m research.evaluate` and saved in backend/nwp_models/.
Each call is appended to backend/live_log.jsonl so `python -m research.monitor` can verify it later.
"""
import datetime as dt
import json
import pickle
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # the pickled post-processors are classes from the research package
MODELS_DIR = HERE / "nwp_models"
DATA_DIR = HERE.parent / "data"
LOG = HERE / "live_log.jsonl"
FORECAST_API = "https://api.open-meteo.com/v1/forecast"
MODEL_IDS = {"gfs": "gfs_seamless", "ecmwf": "ecmwf_ifs025", "icon": "icon_seamless"}
ARCHIVE_HOOK = None  # set by research.update for the scheduled issue: every Open-Meteo response used is archived raw
EVENTS = {"heavy_rain_64": ("precip", ">=", 64.5), "rain_35": ("precip", ">=", 35.5),
          "heat_35": ("tmax", ">=", 35.0), "heat_36": ("tmax", ">=", 36.0), "dry_day": ("precip", "<", 1.0),
          "rain_5": ("precip", ">=", 5.0), "rain_2.5": ("precip", ">=", 2.5)}  # the last two decide spraying and drying
SOW_DOY = {"Virippu": 121, "Mundakan": 258, "Puncha": 349}  # usual sowing (1 May, 15 Sep, 15 Dec) when none is given; confirm with KAU
CROPS = ("rice", "coconut", "banana", "tapioca", "vegetables")
# the hazard that matters most for the crop on the day (rice: by stage; the research evaluation uses the same mapping)
STAGE_HAZARD = {"Germination": "rain_35", "Vegetative": "heat_36", "Panicle": "dry_day", "Flowering": "heat_35", "GrainFilling": "dry_day",
                "Maturity": "rain_35"}
CROP_HAZARD = {"coconut": "dry_day", "banana": "rain_35", "tapioca": "heavy_rain_64", "vegetables": "rain_35"}
CALENDAR_DAYS = 110  # the stage calendar is for a 110-day variety
DRY_SPELL = (0.7, 4)  # a dry spell = at least 4 of the 6 days with >= 70% chance of under 1 mm

_state = {}


# Stub classes so pickle can restore event models saved when experiments.py ran as __main__
class Logistic:
    def predict(self, df): return 1 / (1 + np.exp(-(np.column_stack([np.ones(len(df)), (self._features(df) - self.mu) / self.sd]) @ self.w)))
    def _features(self, df): from research.experiments import event_features; return event_features(df, self.v, self.t).values

class LGBMClassifier:
    def predict(self, df): from research.experiments import event_features; return self.m.predict_proba(event_features(df, self.v, self.t))[:, 1]


_load_lock = threading.Lock()
_log_lock = threading.Lock()


PRODUCTION = MODELS_DIR / "production.json"


def _source():
    """(folder, change key) of the models to serve: the registry version named in production.json (research/registry.py),
    or backend/nwp_models itself when no registry exists yet."""
    if PRODUCTION.exists():
        p = json.loads(PRODUCTION.read_text(encoding="utf-8"))
        return MODELS_DIR / "registry" / p["version"], ("production", PRODUCTION.stat().st_mtime, p["version"])
    return MODELS_DIR, ("meta", (MODELS_DIR / "meta.json").stat().st_mtime)


def _check_hashes(folder):
    """Every file of a registry version must match its manifest; a changed file is never served."""
    import hashlib
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    bad = [f for f, h in m["files"].items() if hashlib.sha256((folder / f).read_bytes()).hexdigest() != h]
    if bad:
        raise RuntimeError(f"{folder.name}: {bad} changed since registration")


def _load():
    """Load models and tables; built into a local dict so concurrent requests never see a half-loaded state.
    With a registry, only the version in production.json is served, after its hashes check out; research runs that
    write model files cannot change it. Without one, reloaded when meta.json changes (written last)."""
    src, key = _source()
    if _state.get("key") == key:
        return _state
    with _load_lock:
        if _state.get("key") == key:
            return _state
        if src != MODELS_DIR:
            try:
                _check_hashes(src)
            except (OSError, RuntimeError, ValueError) as e:
                if _state:  # keep serving the model already loaded
                    print(f"model registry: not switching, {e}")
                    return _state
                raise
        meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
        st = {"meta": meta, "key": key, "source": src.name}
        # our own files written by research/evaluate.py; never load pickles from elsewhere
        if meta.get("served"):  # one calibrated EMOS distribution per variable (research/served.py)
            import research.served  # noqa: F401  (the pickle refers to its classes)
            import io
            import research.served as rs

            class _ServedUnpickler(pickle.Unpickler):  # a pack saved by `python -m research.served` names __main__
                def find_class(self, module, name):
                    if module == "__main__" and hasattr(rs, name):
                        return getattr(rs, name)
                    return super().find_class(module, name)
            st["served"] = _ServedUnpickler(io.BytesIO((src / meta["served"]).read_bytes())).load()
            st["models"] = {}
        else:
            st["served"] = None
            st["models"] = {v: pickle.loads((src / f"{v}.pickle").read_bytes()) for v in meta["deployed"]}
        st["clim"] = pd.read_csv(src / "climatology_mean.csv").set_index(["location", "doy"])
        st["locs"] = pd.read_csv(src / "locations.csv").set_index("location")
        st["calendar"] = pd.read_csv(DATA_DIR / "palakkad_rice_stage_calendar.csv")
        st["advice"] = pd.read_csv(DATA_DIR / "crop_weather_advice.csv")
        # direct hazard-probability models chosen by research/experiments.py (only for hazards where they score better)
        ev_file = src / "events.pickle"
        if not st["served"] and meta.get("event_models") and ev_file.exists():
            import io
            class _Unpickler(pickle.Unpickler):  # remap __main__ classes to ours
                def find_class(self, module, name):
                    if module == "__main__" and name in ("Logistic", "LGBMClassifier"):
                        return globals()[name]
                    return super().find_class(module, name)
            st["events"] = _Unpickler(io.BytesIO(ev_file.read_bytes())).load()
        else:
            st["events"] = {}
        _state.update(st)
    return _state


def locations():
    return sorted(_load()["locs"].index)


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def today_ist():
    """Today's date in India, whatever the server's time zone (forecast leads and 'issued' depend on it)."""
    return dt.datetime.now(IST).date()


_CACHE = {}
FETCH_TTL_S = 1800  # NWP runs update every 6 h; 30 min keeps pages fast without serving stale runs for long


def _cached(key, ttl, fn):
    """Small in-process TTL cache for upstream calls; failures are not cached."""
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _CACHE[key] = (time.time(), val)
    return val


def _fetch(lat, lon):
    out, elev = _cached(("nwp", round(float(lat), 4), round(float(lon), 4)), FETCH_TTL_S, lambda: _fetch_uncached(lat, lon))
    return out.copy(), elev


def _get_forecast(params):
    r = None
    for attempt in range(4):  # Open-Meteo occasionally answers 502/503, or 429 when busy; a farmer should not see that
        try:
            r = requests.get(FORECAST_API, params=params, timeout=30)
            if r.status_code < 500 and r.status_code != 429:
                break
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 3:
                raise
        busy = r is not None and r.status_code == 429
        time.sleep((4 if busy else 1.5) * (attempt + 1))
    r.raise_for_status()
    if ARCHIVE_HOOK:
        try:
            ARCHIVE_HOOK(FORECAST_API, params, r)
        except Exception as e:  # archiving must never stop a forecast
            print(f"archive skipped: {type(e).__name__}")
    return r.json()


def forecast_requests(lat, lon):
    """The two Open-Meteo requests behind every forecast (also used by research.archive_raw, so they cannot diverge)."""
    models = ",".join(MODEL_IDS.values())
    return (dict(latitude=lat, longitude=lon, hourly="temperature_2m,precipitation", models=models,
                 forecast_days=8, timezone="Asia/Kolkata"),  # 8: from 00:00-05:30 IST the API still counts from the UTC date
            dict(latitude=lat, longitude=lon, hourly="precipitation", models=models,
                 forecast_days=9, timezone="GMT"))  # rain window in UTC; day 6 window ends 03 UTC on day 7


def _fetch_uncached(lat, lon):
    from research.fetch import rain_0830
    p_ist, p_utc = forecast_requests(lat, lon)
    j = _get_forecast(p_ist)
    h = pd.DataFrame(j["hourly"])
    h["date"] = pd.to_datetime(h.pop("time")).dt.normalize()
    g = h.groupby("date")
    out = pd.DataFrame(index=g.size().index)
    # rain on the IMD 08:30-08:30 IST window (hours in UTC: 04 UTC on D .. 03 UTC on D+1), as the rain model is trained
    u = pd.DataFrame(_get_forecast(p_utc)["hourly"])
    for short, mid in MODEL_IDS.items():
        out[f"tmax_{short}"] = g[f"temperature_2m_{mid}"].max()
        out[f"tmin_{short}"] = g[f"temperature_2m_{mid}"].min()
        out[f"precip_{short}"] = g[f"precipitation_{mid}"].sum(min_count=24)
        out[f"precip0830_{short}"] = rain_0830(u, f"precipitation_{mid}").reindex(out.index)
    return out, j.get("elevation")


def current(location):
    """Current observed-model conditions from Open-Meteo (cached 10 min); soil moisture in m3/m3 (0-1 cm layer)."""
    return dict(_cached(("current", location), 600, lambda: _current_uncached(location)))


def _current_uncached(location):
    loc = _load()["locs"].loc[location]
    r = requests.get(FORECAST_API, timeout=20, params=dict(
        latitude=loc.latitude, longitude=loc.longitude, timezone="Asia/Kolkata",
        current="temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,surface_pressure,"
                "soil_moisture_0_to_1cm"))
    r.raise_for_status()
    c = r.json()["current"]
    return {"location": location, "temperature": c["temperature_2m"], "humidity": c["relative_humidity_2m"],
            "rainfall": c["precipitation"], "wind": c["wind_speed_10m"], "pressure": c["surface_pressure"],
            "soil_moisture": c.get("soil_moisture_0_to_1cm"), "timestamp": c["time"]}


def hourly(location=None, lat=None, lon=None, hours=24):
    """Next hours from Open-Meteo's best-match model: rain amount and chance, temperature, humidity, wind.
    Uncorrected and unverified (the post-processing covers daily values for days 1-6); cached 15 minutes."""
    if lat is None or lon is None:
        loc = _load()["locs"].loc[location]
        lat, lon = float(loc.latitude), float(loc.longitude)

    def get():
        r = requests.get(FORECAST_API, timeout=20, params=dict(
            latitude=lat, longitude=lon, timezone="Asia/Kolkata", forecast_hours=hours, models="best_match",
            hourly="precipitation,precipitation_probability,temperature_2m,relative_humidity_2m,wind_speed_10m"))
        r.raise_for_status()
        h = r.json()["hourly"]
        return [{"time": t, "rain_mm": p, "rain_chance": pp, "temp": tt, "humidity": rh, "wind": w}
                for t, p, pp, tt, rh, w in zip(h["time"], h["precipitation"], h["precipitation_probability"],
                                               h["temperature_2m"], h["relative_humidity_2m"], h["wind_speed_10m"])]
    rows = _cached(("hourly", round(float(lat), 4), round(float(lon), 4), hours), 900, get)
    return {"location": location, "latitude": lat, "longitude": lon, "hours": rows,
            "source": "Open-Meteo best-match model, uncorrected (the corrected forecast covers days 1-6)"}


def daily_extras(lat, lon):
    """Raw Open-Meteo best-match values per day (uncorrected, unverified): RH max/min, wind max and gusts, and the
    strongest wind 06-10 IST (the usual spraying hours). Cached 30 min."""
    def get():
        j = _get_forecast(dict(  # same retries and raw archiving as the forecast inputs (wind and humidity feed decisions)
            latitude=lat, longitude=lon, timezone="Asia/Kolkata", forecast_days=8, models="best_match",
            daily="relative_humidity_2m_max,relative_humidity_2m_min,wind_speed_10m_max,wind_gusts_10m_max",
            hourly="wind_speed_10m"))
        d, h = j["daily"], j["hourly"]
        hw = pd.Series(h["wind_speed_10m"], index=pd.to_datetime(h["time"]), dtype=float)
        am = hw[(hw.index.hour >= 6) & (hw.index.hour <= 10)]
        morning = am.groupby(am.index.strftime("%Y-%m-%d")).max()
        return {t: {"rh_max": mx, "rh_min": mn, "wind_max": w, "gust_max": g,
                    "wind_morning": None if pd.isna(morning.get(t)) else float(morning[t])}
                for t, mx, mn, w, g in zip(d["time"], d["relative_humidity_2m_max"], d["relative_humidity_2m_min"],
                                           d["wind_speed_10m_max"], d["wind_gusts_10m_max"])}
    return _cached(("extras", round(float(lat), 4), round(float(lon), 4)), FETCH_TTL_S, get)


def humidity(lat, lon):
    """Daily max/min relative humidity for the coming week (Open-Meteo best match, uncorrected)."""
    return {t: (x["rh_max"], x["rh_min"]) for t, x in daily_extras(lat, lon).items()}


# Spray-wind and drying-humidity limits live in decisions.py with the field-work rule.
# Raw-model gusts at which a strong-wind (lodging / bunch-fall) alert is shown.
GUST_ALERT_KMH = 50
STATION_RAIN_KM = 20  # daily rain varies a lot over 30 km (showers), so a gauge is shown only for nearby fields


def recent_rain(lat, lon, n=3):
    """Rain measured at the nearest IMD synoptic station over the last n days (Ogimet SYNOP; each value is the 24 h
    to 08:30 IST the next morning), or None when no station is within STATION_RAIN_KM. Cached one hour."""
    from research.config import STATIONS
    from research.dataset import ogimet_obs
    locs = _load()["locs"]
    near = [(float(np.hypot((locs.loc[x].latitude - lat) * 111.0,
                            (locs.loc[x].longitude - lon) * 111.0 * np.cos(np.radians(lat)))), x)
            for x in STATIONS if x in locs.index]
    if not near:
        return None
    km, name = min(near)
    if km > STATION_RAIN_KM:
        return None
    obs = _cached(("ogimet", name), 3600, lambda: ogimet_obs(STATIONS[name]).set_index("date").stn_precip)
    today = pd.Timestamp(today_ist())
    last = obs[(obs.index >= today - pd.Timedelta(days=n)) & (obs.index < today)].dropna()
    if last.empty:
        return None
    return {"station": f"IMD {name}", "km": round(km, 1),
            "days": {d.date().isoformat(): float(v) for d, v in last.items()},
            "total_mm": round(float(last.sum()), 1), "note": "measured; each day is the 24 h to 08:30 IST the next morning"}


# Weather that favours pests and diseases, following the triggers in KAU's Palakkad agromet advisory bulletins
# ("intermittent rainfall increases blast", "continuous rain: bud rot", "rainy period: Sigatoka") and published
# ranges (sheath blight: Tmax ~34, Tmin ~26 C, morning RH > 90%). These say when to scout, not infection odds.
# "Humid" = afternoon (minimum) RH >= 70%, i.e. leaves stay wet most of the day. Morning RH >= 90% does not discriminate
# in Palakkad: ERA5 2024-25 shows it on 100% of days June-October, while RHmin >= 70% runs from 85% (July) to 3% (Nov).
HUMID_RH_MIN = 70
DISEASE_RULES = [
    # crop, id, rice stages (None = any), trigger, title en / ml, action en / ml, source
    ("rice", "blast", ("Germination", "Vegetative", "Panicle", "Flowering"), "rain_humid",
     "Blast", "ബ്ലാസ്റ്റ് (കുലവാട്ടം)",
     "Look for eye-shaped spots on leaves and dark rot at the panicle neck; spray only on Krishi Bhavan advice.",
     "ഇലകളിൽ കണ്ണിന്റെ ആകൃതിയിലുള്ള പാടുകളും കതിർക്കഴുത്തിൽ കറുപ്പും നോക്കുക; കൃഷിഭവൻ നിർദ്ദേശിച്ചാൽ മാത്രം തളിക്കുക.",
     "KAU agromet advisory bulletin, Palakkad (e.g. No. 39/2025): intermittent rainfall increases blast"),
    ("rice", "sheath_blight", ("Vegetative", "Panicle", "Flowering", "GrainFilling"), "warm_humid",
     "Sheath blight", "പോള കരിച്ചിൽ",
     "Check the lower leaf sheaths for grey-green patches with brown edges, especially in dense patches of the field.",
     "താഴത്തെ ഇലപ്പോളകളിൽ തവിട്ട് അരികുള്ള ചാര-പച്ച പാടുകൾ നോക്കുക, പ്രത്യേകിച്ച് ഇടതൂർന്ന ഭാഗങ്ങളിൽ.",
     "Indian Journal of Agricultural Sciences (PAU): Tmax ~34 C, Tmin ~26 C and morning RH > 90% favour spread"),
    ("rice", "bph", ("Flowering", "GrainFilling", "Maturity"), "warm_humid",
     "Brown plant hopper", "മുഞ്ഞ (ബ്രൗൺ പ്ലാന്റ് ഹോപ്പർ)",
     "Check the base of about 10 hills across the field; drain the field for 3-4 days if hoppers build up.",
     "വയലിന്റെ പല ഭാഗത്തായി 10 ചുവടുകളുടെ അടിഭാഗം പരിശോധിക്കുക; കൂടുതലാണെങ്കിൽ 3-4 ദിവസം വെള്ളം വാർത്തുകളയുക.",
     "KAU Package of Practices (Crops) 2016: warm, humid weather favours hoppers"),
    ("rice", "glume", ("Flowering", "GrainFilling", "Maturity"), "rain_days",
     "Glume discolouration", "നെന്മണി നിറംമാറ്റം",
     "Rain on flowering and ripening panicles discolours the grain; check panicles and ask the Krishi Bhavan before spraying.",
     "പൂവിടുമ്പോഴും മണി മൂക്കുമ്പോഴും മഴ നെന്മണിയുടെ നിറം മാറ്റും; കതിരുകൾ പരിശോധിച്ച് കൃഷിഭവനുമായി ബന്ധപ്പെടുക.",
     "KAU agromet advisory bulletin, Palakkad (No. 39/2025): glume discolouration at maturity"),
    ("coconut", "bud_rot", None, "continuous_rain",
     "Bud rot", "കൂമ്പുചീയൽ",
     "Check the spindle (central) leaf of young palms; protect crowns in clear weather after the rain.",
     "ഇളം തെങ്ങുകളുടെ കൂമ്പോല പരിശോധിക്കുക; മഴ മാറി തെളിഞ്ഞ സമയത്ത് മണ്ട സംരക്ഷിക്കുക.",
     "KAU agromet advisory bulletins: continuous rain raises the chance of bud rot"),
    ("banana", "sigatoka", None, "rain_humid",
     "Sigatoka leaf spot", "സിഗട്ടോക്ക ഇലപ്പുള്ളി",
     "Look for yellow streaks turning into brown spots on leaves; remove badly spotted leaves.",
     "ഇലകളിൽ മഞ്ഞ വരകൾ തവിട്ട് പുള്ളികളാകുന്നത് നോക്കുക; കൂടുതൽ ബാധിച്ച ഇലകൾ മുറിച്ചുമാറ്റുക.",
     "KAU agromet advisory bulletins: Sigatoka risk in rainy periods"),
    ("tapioca", "tuber_rot", None, "waterlogging",
     "Tuber rot", "കിഴങ്ങ് ചീയൽ",
     "Open drains so water does not stand around the plants; keep mounds intact.",
     "ചെടികൾക്ക് ചുറ്റും വെള്ളം കെട്ടിനിൽക്കാതിരിക്കാൻ ചാലുകൾ തുറക്കുക; കൂനകൾ നിലനിർത്തുക.",
     "ICAR-CTCRI: tubers rot in waterlogged soil"),
    ("tapioca", "mealybug", None, "dry_spell",
     "Mealybug", "മീലിമൂട്ട",
     "Dry weather favours mealybugs on shoot tips; cut off and destroy bunched tips.",
     "വരണ്ട കാലാവസ്ഥ മീലിമൂട്ടയ്ക്ക് അനുകൂലം; ചുരുണ്ട തലപ്പുകൾ മുറിച്ച് നശിപ്പിക്കുക.",
     "ICAR-CTCRI: mealybug worse in dry weather"),
    ("vegetables", "fungal", None, "rain_humid",
     "Leaf spots, wilt and damping off", "ഇലപ്പുള്ളി, വാട്ടം, തൈചീയൽ",
     "Keep beds drained, avoid overhead watering, and remove plants that wilt suddenly.",
     "തടങ്ങളിൽ വെള്ളം കെട്ടാതെ നോക്കുക, മുകളിൽ നിന്ന് നനയ്ക്കരുത്, പെട്ടെന്ന് വാടുന്ന ചെടികൾ പറിച്ചുമാറ്റുക.",
     "KAU Package of Practices (Crops) 2016: warm, wet weather favours fungal and bacterial diseases"),
]


def weather_signals(days, rh):
    """Counts over the forecast days that the disease rules use. A wet day = less than 50% chance of a dry day."""
    wet = [(d["hazards"].get("dry_day", 1) < 0.5) for d in days]
    run = best = 0
    for w in wet:
        run = run + 1 if w else 0
        best = max(best, run)
    rhmin = [rh.get(d["date"], (None, None))[1] for d in days]
    humid = sum(1 for x in rhmin if x is not None and x >= HUMID_RH_MIN)
    warm_humid = sum(1 for d, x in zip(days, rhmin) if x is not None and x >= HUMID_RH_MIN
                     and 28 <= (d["quantiles"].get("tmax", {}).get("p50") or 0) <= 35
                     and (d["quantiles"].get("tmin", {}).get("p50") or 0) >= 22)
    return {"wet_days": sum(wet), "longest_wet_run": best, "humid_days": humid, "warm_humid_days": warm_humid,
            "dry_days": sum(1 for d in days if d["hazards"].get("dry_day", 0) >= 0.7),
            "heavy_rain": max((d["hazards"].get("rain_35", 0) for d in days), default=0), "n": len(days),
            "rh_known": all(x is not None for x in rhmin)}


def _trigger(kind, s):
    """(level, reason en, reason ml) or None. Levels: 'high' (scout now) or 'watch'."""
    n = s["n"]
    if kind == "rain_humid" and s["rh_known"]:
        if s["wet_days"] >= 2 and s["humid_days"] >= 3:
            lvl = "high" if s["wet_days"] >= 3 and s["humid_days"] >= 4 else "watch"
            return lvl, (f"Rain likely on {s['wet_days']} of {n} days and humid all day on {s['humid_days']}"), \
                (f"{n} ദിവസത്തിൽ {s['wet_days']} ദിവസം മഴയും {s['humid_days']} ദിവസം ഉയർന്ന ഈർപ്പവും")
    if kind == "warm_humid" and s["rh_known"] and s["warm_humid_days"] >= 3:
        lvl = "high" if s["warm_humid_days"] >= 4 else "watch"
        return lvl, f"Warm and humid all day on {s['warm_humid_days']} of {n} days", \
            f"{n} ദിവസത്തിൽ {s['warm_humid_days']} ദിവസം ചൂടും ഉയർന്ന ഈർപ്പവും"
    if kind == "rain_days" and s["wet_days"] >= 2:
        lvl = "high" if s["wet_days"] >= 4 else "watch"
        return lvl, f"Rain likely on {s['wet_days']} of {n} days", f"{n} ദിവസത്തിൽ {s['wet_days']} ദിവസം മഴ സാധ്യത"
    if kind == "continuous_rain" and s["longest_wet_run"] >= 3:
        lvl = "high" if s["longest_wet_run"] >= 4 else "watch"
        return lvl, f"Rain likely {s['longest_wet_run']} days in a row", f"തുടർച്ചയായി {s['longest_wet_run']} ദിവസം മഴ സാധ്യത"
    if kind == "waterlogging" and s["longest_wet_run"] >= 3 and s["heavy_rain"] >= 0.3:
        return "high", f"Rain {s['longest_wet_run']} days in a row with a {s['heavy_rain']:.0%} chance of heavy rain", \
            f"തുടർച്ചയായി {s['longest_wet_run']} ദിവസം മഴ, കനത്ത മഴയ്ക്ക് {s['heavy_rain']:.0%} സാധ്യത"
    if kind == "dry_spell" and s["dry_days"] >= 5:
        return "watch", f"Dry on {s['dry_days']} of {n} days", f"{n} ദിവസത്തിൽ {s['dry_days']} ദിവസം വരണ്ട കാലാവസ്ഥ"
    return None


def disease_risk(crop, days, rh):
    """Pests and diseases the coming week's weather favours for this crop (and rice stage)."""
    s = weather_signals(days, rh)
    stages = {d["rice_stage"] for d in days if d.get("rice_stage")}
    out = []
    for c, rid, st, kind, title, title_ml, action, action_ml, source in DISEASE_RULES:
        if c != crop or (st is not None and not stages & set(st)):
            continue
        hit = _trigger(kind, s)
        if hit:
            out.append({"id": rid, "level": hit[0], "title": title, "title_ml": title_ml, "reason": hit[1],
                        "reason_ml": hit[2], "action": action, "action_ml": action_ml, "source": source})
    return sorted(out, key=lambda r: r["level"] != "high"), s


def _prob(qrow, levels, t, op):
    lo, hi = levels[0] / 2, 1 - (1 - levels[-1]) / 2
    cdf = np.interp(t, qrow, levels, left=lo, right=hi) if qrow[-1] > qrow[0] else (lo if t < qrow[0] else hi)
    return float(1 - cdf if op == ">=" else cdf)


def _stage(date, season, sowing_date, variety_days=None):
    """Rice stage on a date. For a variety longer or shorter than the 110-day calendar the vegetative phase absorbs
    the difference: the reproductive and ripening phases of rice last about the same in every variety (IRRI)."""
    cal = _load()["calendar"]
    if sowing_date:
        day = (date - pd.Timestamp(sowing_date)).days + 1
        season = season or "Virippu"
    else:
        day = (date.dayofyear - SOW_DOY[season or "Virippu"]) % 365 + 1
    shift = (variety_days or CALENDAR_DAYS) - CALENDAR_DAYS
    rows = cal[cal.season == (season or "Virippu")]
    veg = rows[rows.stage_name == "Vegetative"].iloc[0]
    if shift and day >= veg.start_day:
        if day <= veg.end_day + shift:
            return "Vegetative"
        day -= shift
    rows = rows[(rows.start_day <= day) & (rows.end_day >= day)]
    return rows.stage_name.iloc[0] if len(rows) else None


def work_windows(days):
    """Field-work calls per day from the verified rain probabilities: the cost-loss rule in decisions.py, the same rule
    whose track record research/served.py publishes."""
    import decisions
    return decisions.work_windows(days)


WIND_ALERT = {  # strong-wind actions by crop; raw-model gusts, so worded as "possible"
    "rice": ("Strong gusts possible ({g:.0f} km/h on {day}). A crop near harvest can lodge: keep field water low and "
             "harvest mature grain early.",
             "ശക്തമായ കാറ്റിന് സാധ്യത ({day}-ന് {g:.0f} കി.മീ./മണിക്കൂർ). കൊയ്ത്തിനടുത്ത നെല്ല് വീഴാം: വെള്ളം കുറച്ചു "
             "നിർത്തുക, മൂത്ത നെല്ല് നേരത്തെ കൊയ്യുക."),
    "banana": ("Strong gusts possible ({g:.0f} km/h on {day}): prop or tie plants carrying bunches today.",
               "ശക്തമായ കാറ്റിന് സാധ്യത ({day}-ന് {g:.0f} കി.മീ./മണിക്കൂർ): കുലച്ച വാഴകൾക്ക് ഇന്നുതന്നെ താങ്ങ് നൽകുക."),
    "coconut": ("Strong gusts possible ({g:.0f} km/h on {day}): keep away from tall palms during the wind.",
                "ശക്തമായ കാറ്റിന് സാധ്യത ({day}-ന് {g:.0f} കി.മീ./മണിക്കൂർ): കാറ്റുള്ളപ്പോൾ ഉയരമുള്ള തെങ്ങുകൾക്കടുത്ത് നിൽക്കരുത്."),
    "tapioca": ("Strong gusts possible ({g:.0f} km/h on {day}): tall plants may lodge; earth up the base.",
                "ശക്തമായ കാറ്റിന് സാധ്യത ({day}-ന് {g:.0f} കി.മീ./മണിക്കൂർ): ഉയരമുള്ള ചെടികൾ വീഴാം; ചുവട്ടിൽ മണ്ണ് കൂട്ടുക."),
    "vegetables": ("Strong gusts possible ({g:.0f} km/h on {day}): stake climbing and tall plants.",
                   "ശക്തമായ കാറ്റിന് സാധ്യത ({day}-ന് {g:.0f} കി.മീ./മണിക്കൂർ): പടരുന്നതും ഉയരമുള്ളതുമായ ചെടികൾക്ക് താങ്ങ് നൽകുക."),
}


HEAVY_RAIN_ALERT = (0.3, 0.1)  # P(>= 35.5 mm) or P(>= 64.5 mm) on any day: worth preparing for
RAIN_ALERT = {  # what to do before heavy rain, by crop (general agronomic guidance; KAU agromet bulletins give the same)
    "rice": ("Heavy rain possible on {day} ({p35} chance of 35 mm or more, {p64} of 64 mm or more). Clear field drains and "
             "bund outlets, keep fertiliser and spraying until after the rain, and harvest mature grain before it.",
             "{day}-ന് കനത്ത മഴയ്ക്ക് സാധ്യത (35 മി.മീ.+ {p35}, 64 മി.മീ.+ {p64}). വയലിലെ ചാലുകളും വരമ്പിലെ വെള്ളം ഒഴുകിപ്പോകുന്ന "
             "വഴികളും വൃത്തിയാക്കുക; വളവും മരുന്നും മഴ കഴിഞ്ഞ്; മൂത്ത നെല്ല് മുമ്പേ കൊയ്യുക."),
    "coconut": ("Heavy rain possible on {day} ({p35} chance of 35 mm or more): open drains around the basins; delay "
                "fertiliser until the rain passes.",
                "{day}-ന് കനത്ത മഴയ്ക്ക് സാധ്യത (35 മി.മീ.+ {p35}): തടങ്ങൾക്ക് ചുറ്റുമുള്ള ചാലുകൾ തുറക്കുക; വളം മഴ കഴിഞ്ഞ്."),
    "banana": ("Heavy rain possible on {day} ({p35} chance of 35 mm or more): open drains so water does not stand around "
               "the plants, and prop plants carrying bunches.",
               "{day}-ന് കനത്ത മഴയ്ക്ക് സാധ്യത (35 മി.മീ.+ {p35}): വെള്ളം കെട്ടാതിരിക്കാൻ ചാലുകൾ തുറക്കുക; കുലച്ച വാഴകൾക്ക് താങ്ങ് നൽകുക."),
    "tapioca": ("Heavy rain possible on {day} ({p35} chance of 35 mm or more): open drains and keep mounds intact; "
                "waterlogging rots tubers.",
                "{day}-ന് കനത്ത മഴയ്ക്ക് സാധ്യത (35 മി.മീ.+ {p35}): ചാലുകൾ തുറക്കുക, കൂനകൾ നിലനിർത്തുക; വെള്ളം കെട്ടിയാൽ കിഴങ്ങ് ചീയും."),
    "vegetables": ("Heavy rain possible on {day} ({p35} chance of 35 mm or more): drain beds, stake plants and delay "
                   "spraying and fertiliser.",
                   "{day}-ന് കനത്ത മഴയ്ക്ക് സാധ്യത (35 മി.മീ.+ {p35}): തടങ്ങളിലെ വെള്ളം വാർക്കുക, താങ്ങ് നൽകുക, മരുന്നും വളവും പിന്നീട്."),
}


def rain_alerts(crop, days):
    """One alert for the wettest day when heavy rain is a real possibility (IMD heavy-rain categories)."""
    cand = [(d["hazards"].get("rain_35", 0), d["hazards"].get("heavy_rain_64", 0), d["date"]) for d in days
            if d["hazards"].get("rain_35") is not None]
    hit = [c for c in cand if c[0] >= HEAVY_RAIN_ALERT[0] or c[1] >= HEAVY_RAIN_ALERT[1]]
    if not hit:
        return []
    p35, p64, day = max(hit)
    pc = lambda p: "under 5%" if p < 0.05 else f"{p:.0%}"
    en, ml = RAIN_ALERT[crop]
    return [{"kind": "heavy_rain", "date": day, "text": en.format(day=day, p35=pc(p35), p64=pc(p64)),
             "text_ml": ml.format(day=day, p35=pc(p35), p64=pc(p64)),
             "source": "Verified rain chances (IMD categories 35.5 and 64.5 mm); general agronomic guidance"}]


def wind_alerts(crop, days):
    top = max(((d.get("wx", {}).get("gust_max") or 0, d["date"]) for d in days), default=(0, None))
    if top[0] < GUST_ALERT_KMH:
        return []
    en, ml = WIND_ALERT[crop]
    return [{"kind": "strong_wind", "text": en.format(g=top[0], day=top[1]), "text_ml": ml.format(g=top[0], day=top[1]),
             "source": "Open-Meteo best-match wind gusts (uncorrected); general agronomic guidance"}]


def crop_advice(crop, days):
    """Per-day advice when a crop/stage hazard passes its threshold, and weekly alerts (dry spell) for the crop."""
    rules = _load()["advice"]
    rules = rules[rules.crop == crop]
    for d in days:
        stage = d["rice_stage"] if crop == "rice" else None
        for r in rules[(rules.hazard != "dry_spell") & ((rules.stage == "*") | (rules.stage == stage))].itertuples():
            p = d["hazards"].get(r.hazard)
            if p is not None and p >= r.min_prob:
                d["advice"].append(f"{r.advice} (probability {p:.0%})")
                d["advice_ml"].append(f"{r.advice_ml} (സാധ്യത {p:.0%})")
    p_min, n_min = DRY_SPELL
    n_dry = sum(1 for d in days if (d["hazards"].get("dry_day") or 0) >= p_min)
    alerts = []
    if n_dry >= n_min:
        alerts += [{"kind": "dry_spell", "days": n_dry, "text": r.advice, "text_ml": r.advice_ml, "source": r.source}
                   for r in rules[rules.hazard == "dry_spell"].itertuples()]
    return alerts


# approximate extent of Palakkad district; points outside are refused rather than extrapolated
DISTRICT_BOUNDS = {"lat": (10.25, 11.30), "lon": (76.00, 77.10)}  # Palakkad district plus the Coimbatore verification station


def nearest(lat, lon):
    locs = _load()["locs"]
    km = np.hypot((locs.latitude - lat) * 111.0, (locs.longitude - lon) * 111.0 * np.cos(np.radians(lat)))
    return km.idxmin(), float(km.min())


def forecast(location=None, season=None, sowing_date=None, lat=None, lon=None, crop="rice", variety_days=None,
             log_source="app", stage=None):
    """Forecast for a verified location, or for any point in the district (lat/lon) using that point's own NWP
    forecasts and elevation with the nearest verified location's climatology. `crop` selects the advice rules;
    `variety_days` (rice, 90-160) adjusts the stage calendar to the variety's duration."""
    s = _load()
    # bad parameters are ValueError (HTTP 400); an unknown location stays KeyError (HTTP 404)
    if crop not in CROPS:
        raise ValueError(f"crop must be one of {CROPS}")
    if variety_days is not None and not 90 <= variety_days <= 160:
        raise ValueError("variety_days must be between 90 and 160")
    if season is not None and season not in SOW_DOY:
        raise ValueError(f"season must be one of {list(SOW_DOY)}")
    if stage is not None and stage not in STAGE_HAZARD:
        raise ValueError(f"stage must be one of {list(STAGE_HAZARD)}")
    if sowing_date is not None:
        sowing_date = pd.Timestamp(sowing_date).date().isoformat()
        if pd.Timestamp(sowing_date).date() > today_ist() + dt.timedelta(days=60):
            raise ValueError("sowing_date is more than 60 days in the future")
    stage_seen, point = stage, None
    if lat is not None and lon is not None:
        b = DISTRICT_BOUNDS
        if not (b["lat"][0] <= lat <= b["lat"][1] and b["lon"][0] <= lon <= b["lon"][1]):
            raise ValueError(f"({lat}, {lon}) is outside the area the forecast covers {b}")
        location, dist = nearest(lat, lon)
        point = {"latitude": lat, "longitude": lon, "nearest_verified_location": location, "distance_km": round(dist, 1)}
    elif location not in s["locs"].index:
        raise KeyError(f"unknown location {location!r}; choose from {locations()}")
    loc = s["locs"].loc[location]
    levels = np.array(s["meta"]["quantiles"])
    raw, api_elev = _fetch(lat, lon) if point else _fetch(loc.latitude, loc.longitude)
    f_lat, f_lon = (lat, lon) if point else (loc.latitude, loc.longitude)
    f_elev = api_elev if point and api_elev is not None else loc.elevation_m
    today = pd.Timestamp(today_ist())
    raw = raw[[1 <= (d - today).days <= 6 for d in raw.index]]  # trained and verified for lead days 1-6
    if s["meta"].get("rain_window") == "0830":  # the rain model learned gauge rain to 08:30 IST: give it that window
        for m in s["meta"]["sources"]:
            raw[f"precip_{m}"] = raw[f"precip0830_{m}"]
    X = raw.copy()
    X["lead"] = [(d - today).days for d in raw.index]
    X["doy"] = np.minimum(raw.index.dayofyear, 365)
    X["sin_doy"], X["cos_doy"] = np.sin(2 * np.pi * X.doy / 365), np.cos(2 * np.pi * X.doy / 365)
    X["latitude"], X["longitude"], X["elevation_m"] = f_lat, f_lon, f_elev
    sources = s["meta"]["sources"]
    q, dist, used = {}, {}, {}
    S = s.get("served")
    seas = np.where(raw.index.month <= 5, 0, np.where(raw.index.month <= 9, 1, 2))  # as research.served.season_of
    own = None if point else location  # a station's own EMOS is for the station; a nearby point gets the pooled one
    for v in (("tmax", "tmin", "precip") if S else s["models"]):
        X[f"clim_mean_{v}"] = [s["clim"].loc[(location, d), f"clim_mean_{v}"] for d in X.doy]
        q[v] = np.full((len(X), len(levels)), np.nan)
        if S:  # any available subset of the NWP models (a missing model falls back, never blanks the forecast)
            mu, sd, used[v] = S.params(X, v, own)
            ok = ~np.isnan(mu)
            dist[v] = (mu, sd)
            if ok.any():
                q[v][ok] = S.quantiles(v, mu[ok], sd[ok], seas[ok], levels, own)
            continue
        model = s["models"][v]
        ok = X[[f"{v}_{m}" for m in sources]].notna().all(axis=1).values
        if ok.any():
            q[v][ok] = model.predict(X[ok])
    pick = {"p05": 0, "p25": 4, "p50": 9, "p75": 14, "p95": 18}
    p_direct = {}
    for ev, model in s["events"].items():
        v = EVENTS[ev][0]
        ok = X[[f"{v}_{m}" for m in sources]].notna().all(axis=1).values
        p_direct[ev] = np.full(len(X), np.nan)
        if ok.any():
            p_direct[ev][ok] = model.predict(X[ok])
    days = []
    for k, (date, r) in enumerate(raw.iterrows()):
        day = {"date": date.date().isoformat(), "lead": int(X.lead.iloc[k]), "quantiles": {}, "hazards": {},
               "raw": {v: {m: (None if pd.isna(r[f"{v}_{m}"]) else float(r[f"{v}_{m}"])) for m in sources} for v in q}}
        for v in q:
            if not np.isnan(q[v][k]).any():
                day["quantiles"][v] = {name: float(q[v][k][i]) for name, i in pick.items()}
                if S:
                    mu, sd = (a[k:k + 1] for a in dist[v])
                    day["quantiles"][v]["mean"] = float(S.mean(v, mu, sd, seas[k:k + 1], own)[0])
        if S:  # every chance from the same calibrated distribution as the amounts: they cannot contradict
            for ev, (v, op, t) in EVENTS.items():
                if v in day["quantiles"]:
                    mu, sd = (a[k:k + 1] for a in dist[v])
                    day["hazards"][ev] = float(S.prob(v, mu, sd, seas[k:k + 1], t, op, own)[0])
            missing = sorted({m for v in used for m in sources if used[v][k] is not None and m not in used[v][k]})
            day["models_missing"] = missing  # non-empty = forecast made without these models (less certain)
        event_methods = {} if S else s["meta"].get("event_models", {})
        for ev, (v, op, t) in (() if S else EVENTS.items()):
            method = event_methods.get(ev)
            if method == "raw_ens":
                # use raw NWP ensemble quantiles
                raw_vals = [r[f"{v}_{m}"] for m in sources if pd.notna(r.get(f"{v}_{m}"))]
                if len(raw_vals) == len(sources):
                    raw_q = np.quantile(raw_vals, levels)
                    day["hazards"][ev] = _prob(raw_q, levels, t, op)
            elif ev in p_direct and not np.isnan(p_direct[ev][k]):
                # use direct event model (logistic/lgbm_clf)
                day["hazards"][ev] = float(p_direct[ev][k])
            elif v in day["quantiles"]:
                # fallback: use QRNN quantiles
                day["hazards"][ev] = _prob(q[v][k], levels, t, op)
        stage = (stage_seen or _stage(date, season, sowing_date, variety_days)) if crop == "rice" else None
        day["rice_stage"] = stage
        day["focus_hazard"] = STAGE_HAZARD.get(stage) if crop == "rice" else CROP_HAZARD[crop]
        # 1991-2020 ERA5 average for this date at the nearest verified location, to say "hotter/wetter than usual"
        day["normal"] = {v: round(float(s["clim"].loc[(location, int(X.doy.iloc[k])), f"clim_mean_{v}"]), 1)
                         for v in q if f"clim_mean_{v}" in s["clim"].columns}
        day["advice"], day["advice_ml"] = [], []
        days.append(day)
    alerts = crop_advice(crop, days)
    try:
        wx = daily_extras(f_lat, f_lon)
    except requests.RequestException:
        wx = {}  # wind and humidity checks are skipped; rain-only rules still run
    rh = {t: (x["rh_max"], x["rh_min"]) for t, x in wx.items()}
    for day in days:
        day["wx"] = wx.get(day["date"], {})
        day["rh"] = dict(zip(("max", "min"), rh.get(day["date"], (None, None))))
    for day, w in zip(days, work_windows(days)):
        day["work"] = w
    import decisions
    job_plan = decisions.plan(days)
    alerts += rain_alerts(crop, days) + wind_alerts(crop, days)
    risks, signals = disease_risk(crop, days, rh)
    out = {"location": location, "point": point, "issued": today.date().isoformat(),
           "models_trained_through": s["meta"]["trained_through"], "methods": s["meta"]["deployed"],
           "hazard_methods": {ev: s["meta"].get("event_models", {}).get(ev, "quantiles") for ev in EVENTS},
           "rain_trained_on": s["meta"].get("rain_target", "ERA5"),
           "rain_window": s["meta"].get("rain_window") or "calendar",  # "0830": each day's rain is 08:30 to 08:30 next day
           "season": season, "sowing_date": sowing_date, "crop": crop, "variety_days": variety_days,
           "alerts": alerts, "disease_risk": risks, "weather_signals": signals, "plan": job_plan, "days": days}
    try:
        # only verified locations are logged (research.monitor scores them later); log_source=None (cache warm-up) is
        # not a forecast anyone saw, so it is not logged
        if point is None and log_source:
            full = [d | {"q19": {v: [round(float(x), 3) for x in q[v][k]] for v in q if not np.isnan(q[v][k]).any()}}
                    for k, d in enumerate(days)]
            line = json.dumps({k: out[k] for k in ("location", "issued", "rain_window")} | {
                "source": log_source, "methods": s["meta"]["deployed"], "trained_through": s["meta"]["trained_through"],
                "refitted_at": s["meta"].get("refitted_at"), "logged_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "days": full}) + "\n"
            with _log_lock, open(LOG, "a", encoding="utf-8") as f:  # the district map logs from several threads
                f.write(line)
    except OSError:
        pass  # logging is best-effort; the forecast itself is still returned
    return out


_shadow = {}


def log_shadow(location):
    """Shadow forecasts (research/shadow.py: MOS, LightGBM, QRNN, Transformer) for a verified location, logged with
    source 'shadow' for verification only; never returned to the app. Uses the same NWP inputs as forecast() (the
    30-minute cache, so no new downloads right after the scheduled forecast)."""
    folder = MODELS_DIR / "shadow"
    man = folder / "manifest.json"
    if not man.exists():
        return 0
    key = man.stat().st_mtime
    if _shadow.get("key") != key:
        m = json.loads(man.read_text(encoding="utf-8"))
        if not all((folder / f).exists() for f in m["files"]):
            return 0  # models not trained on this machine: python -m research.shadow train
        _shadow.clear()
        _shadow.update(key=key, meta=m, models={f[:-7]: pickle.loads((folder / f).read_bytes()) for f in m["files"]})
    s = _load()
    loc = s["locs"].loc[location]
    raw, _ = _fetch(loc.latitude, loc.longitude)
    today = pd.Timestamp(today_ist())
    raw = raw[[1 <= (d - today).days <= 6 for d in raw.index]]
    for m in s["meta"]["sources"]:  # shadow rain models learned gauge rain on the 08:30 window, like the served one
        raw[f"precip_{m}"] = raw[f"precip0830_{m}"]
    X = raw.copy()  # same features as forecast() for a verified location
    X["lead"] = [(d - today).days for d in raw.index]
    X["doy"] = np.minimum(raw.index.dayofyear, 365)
    X["sin_doy"], X["cos_doy"] = np.sin(2 * np.pi * X.doy / 365), np.cos(2 * np.pi * X.doy / 365)
    X["latitude"], X["longitude"], X["elevation_m"] = loc.latitude, loc.longitude, loc.elevation_m
    for v in ("tmax", "tmin", "precip"):
        X[f"clim_mean_{v}"] = [s["clim"].loc[(location, d), f"clim_mean_{v}"] for d in X.doy]
    lines = []
    for method in _shadow["meta"]["methods"]:
        days = [{"date": d.date().isoformat(), "lead": int(X.lead.iloc[k]), "quantiles": {}, "q19": {}} for k, d in enumerate(raw.index)]
        for v in ("tmax", "tmin", "precip"):
            model = _shadow["models"].get(f"{v}_{method}")
            ok = X[[f"{v}_{m}" for m in s["meta"]["sources"]]].notna().all(axis=1).values
            if model is None or not ok.any():
                continue
            q = np.full((len(X), 19), np.nan)
            q[ok] = model.predict(X[ok])
            for k, day in enumerate(days):
                if ok[k]:
                    day["q19"][v] = [round(float(x), 3) for x in q[k]]
                    day["quantiles"][v] = {"p50": float(q[k][9])}
        lines.append(json.dumps({"location": location, "issued": today.date().isoformat(), "rain_window": "0830",
                                 "source": "shadow", "method": method, "trained_through": _shadow["meta"]["trained_through"],
                                 "logged_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "days": days}) + "\n")
    with _log_lock, open(LOG, "a", encoding="utf-8") as f:
        f.writelines(lines)
    return len(lines)


def calendar(season):
    """Rice stage calendar used for the stage-hazard mapping (days counted from sowing)."""
    cal = _load()["calendar"]
    rows = cal[cal.season == season].sort_values("start_day")
    return [{"stage": r.stage_name, "start_day": int(r.start_day), "end_day": int(r.end_day),
             "sensitivity": r.sensitivity_level, "critical_variable": r.critical_variable} for r in rows.itertuples()]


# FAO-56 Table 12 rice Kc (initial 1.05, mid-season 1.20, late 0.90-0.60), assigned per calendar stage
KC_RICE = {"Germination": 1.05, "Vegetative": 1.10, "Panicle": 1.20, "Flowering": 1.20, "GrainFilling": 1.05, "Maturity": 0.90}
# FAO-56 Table 12 mid-season Kc (no stage calendar for these crops): coconut 1.00, banana first year 1.10,
# cassava (tapioca) year one 0.80, tomato 1.15 standing in for vegetables
KC_CROP = {"coconut": 1.00, "banana": 1.10, "tapioca": 0.80, "vegetables": 1.15}


def water_balance(location=None, season=None, sowing_date=None, lat=None, lon=None, crop="rice", variety_days=None,
                  stage=None, perc_mm=None):
    """Daily crop water use (Kc x FAO-56 ET0 from Open-Meteo) against expected post-processed rain, days 1-6.
    perc_mm: seepage and percolation of a flooded rice field (mm/day, from the field's soil); added for rice only."""
    if perc_mm is not None and not 0 <= perc_mm <= 40:
        raise ValueError("perc_mm must be between 0 and 40")
    f = forecast(location, season, sowing_date, lat, lon, crop, variety_days, stage=stage)
    loc = _load()["locs"].loc[f["location"]]
    e_lat, e_lon = (lat, lon) if lat is not None else (loc.latitude, loc.longitude)
    try:
        measured = recent_rain(float(e_lat), float(e_lon))
    except Exception:  # station file missing or unreadable: the balance still works without it
        measured = None

    def get_et0():
        r = requests.get(FORECAST_API, timeout=30, params=dict(latitude=e_lat, longitude=e_lon,
                         daily="et0_fao_evapotranspiration", forecast_days=8, timezone="Asia/Kolkata"))
        r.raise_for_status()
        return dict(zip(r.json()["daily"]["time"], r.json()["daily"]["et0_fao_evapotranspiration"]))
    et0 = _cached(("et0", round(float(e_lat), 4), round(float(e_lon), 4)), FETCH_TTL_S, get_et0)
    days = []
    for d in f["days"]:
        e, kc = et0.get(d["date"]), (KC_RICE.get(d["rice_stage"]) if crop == "rice" else KC_CROP[crop])
        qp = d["quantiles"].get("precip", {})
        rain = qp.get("mean", qp.get("p50"))  # expected rain: the median is ~0 on showery days and overstates the need
        etc = None if e is None or kc is None else round(e * kc + ((perc_mm or 0) if crop == "rice" else 0), 2)
        # shortcut: 80% of daily rain counted as effective; replace with a soil-specific model if field data exist
        eff = None if rain is None else round(0.8 * rain, 2)
        days.append({"date": d["date"], "stage": d["rice_stage"], "et0": e, "kc": kc, "etc": etc,
                     "rain_p50": qp.get("p50"), "rain_expected": rain, "effective_rain": eff,
                     "deficit": None if etc is None or eff is None else round(max(0.0, etc - eff), 2)})
    return {"location": f["location"], "point": f["point"], "issued": f["issued"], "days": days,
            "recent_rain": measured,
            "perc_mm": perc_mm if crop == "rice" else None,
            "method": "ETc = Kc x ET0 (FAO-56)" + (f" + {perc_mm} mm/day seepage and percolation (field soil)" if perc_mm and crop == "rice" else "") +
                      "; ET0 from Open-Meteo; rain = expected (mean) post-processed rain; effective rain = 0.8 x rain"}


def district_overview(season=None, log_source="app"):
    """Compact summary for every verified location (fetched in parallel) for the district map.
    log_source=None for the background warm-up, whose forecasts nobody sees (not logged)."""
    from concurrent.futures import ThreadPoolExecutor

    from research.config import EXTRA_LOCATIONS  # one point each at the IMD station, outside Palakkad district
    outside = {x["location"] for x in EXTRA_LOCATIONS}

    def one(name):
        try:
            f = forecast(name, season, log_source=log_source)
        except Exception as e:  # one failing location should not blank the whole map
            return {"location": name, "error": str(e)}
        loc = _load()["locs"].loc[name]
        peak = {ev: max(((d["hazards"].get(ev, 0.0), d["date"]) for d in f["days"]), default=(None, None))
                for ev in EVENTS}
        return {"location": name, "outside_district": name in outside,
                "latitude": float(loc.latitude), "longitude": float(loc.longitude),
                "elevation_m": float(loc.elevation_m), "issued": f["issued"],
                "peak_hazards": {ev: {"probability": p, "date": d} for ev, (p, d) in peak.items()},
                "disease_risk": [{"id": r["id"], "title": r["title"], "title_ml": r["title_ml"], "level": r["level"]}
                                 for r in f.get("disease_risk", [])],
                "days": [{"date": d["date"], "tmax": d["quantiles"].get("tmax", {}).get("p50"),
                          "precip": d["quantiles"].get("precip", {}).get("p50")} for d in f["days"]]}

    def build():
        with ThreadPoolExecutor(max_workers=6) as pool:
            return list(pool.map(one, locations()))
    rows = _cached(("district", season), 900, build)
    if any("error" in r for r in rows):  # do not keep a partial map for 15 minutes
        _CACHE.pop(("district", season), None)
    return rows

