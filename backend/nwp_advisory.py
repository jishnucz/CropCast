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
EVENTS = {"heavy_rain_64": ("precip", ">=", 64.5), "rain_35": ("precip", ">=", 35.5),
          "heat_35": ("tmax", ">=", 35.0), "heat_36": ("tmax", ">=", 36.0), "dry_day": ("precip", "<", 1.0)}
SOW_DOY = {"Virippu": 152, "Mundakan": 274}
STAGE_ADVICE = {
    "Germination": ("rain_35", "Heavy rain likely at germination: keep drainage channels open to avoid seed rot."),
    "Vegetative": ("heat_36", "Heat above 36 C likely: maintain 2-3 cm standing water."),
    "Flowering": ("heat_35", "Heat above 35 C likely at flowering: keep 5-7 cm standing water; avoid N top-dressing."),
    "GrainFilling": ("dry_day", "Dry weather likely at grain filling: plan supplementary irrigation."),
    "Maturity": ("rain_35", "Heavy rain likely near maturity: harvest early if grain is mature."),
}

_state = {}


# Stub classes so pickle can restore event models saved when experiments.py ran as __main__
class Logistic:
    def predict(self, df): return 1 / (1 + np.exp(-(np.column_stack([np.ones(len(df)), (self._features(df) - self.mu) / self.sd]) @ self.w)))
    def _features(self, df): from research.experiments import event_features; return event_features(df, self.v, self.t).values

class LGBMClassifier:
    def predict(self, df): from research.experiments import event_features; return self.m.predict_proba(event_features(df, self.v, self.t))[:, 1]


_load_lock = threading.Lock()


def _load():
    """Load models and tables once; built into a local dict so concurrent requests never see a half-loaded state."""
    if _state:
        return _state
    with _load_lock:
        if _state:
            return _state
        meta = json.loads((MODELS_DIR / "meta.json").read_text(encoding="utf-8"))
        st = {"meta": meta}
        # our own files written by research/evaluate.py; never load pickles from elsewhere
        st["models"] = {v: pickle.loads((MODELS_DIR / f"{v}.pickle").read_bytes()) for v in meta["deployed"]}
        st["clim"] = pd.read_csv(MODELS_DIR / "climatology_mean.csv").set_index(["location", "doy"])
        st["locs"] = pd.read_csv(MODELS_DIR / "locations.csv").set_index("location")
        st["calendar"] = pd.read_csv(DATA_DIR / "palakkad_rice_stage_calendar.csv")
        # direct hazard-probability models chosen by research/experiments.py (only for hazards where they score better)
        ev_file = MODELS_DIR / "events.pickle"
        if meta.get("event_models") and ev_file.exists():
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


def _fetch_uncached(lat, lon):
    r = requests.get(FORECAST_API, params=dict(latitude=lat, longitude=lon, hourly="temperature_2m,precipitation",
                                               models=",".join(MODEL_IDS.values()), forecast_days=7,
                                               timezone="Asia/Kolkata"), timeout=30)
    r.raise_for_status()
    j = r.json()
    h = pd.DataFrame(j["hourly"])
    h["date"] = pd.to_datetime(h.pop("time")).dt.normalize()
    g = h.groupby("date")
    out = pd.DataFrame(index=g.size().index)
    for short, mid in MODEL_IDS.items():
        out[f"tmax_{short}"] = g[f"temperature_2m_{mid}"].max()
        out[f"tmin_{short}"] = g[f"temperature_2m_{mid}"].min()
        out[f"precip_{short}"] = g[f"precipitation_{mid}"].sum(min_count=24)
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


def _prob(qrow, levels, t, op):
    lo, hi = levels[0] / 2, 1 - (1 - levels[-1]) / 2
    cdf = np.interp(t, qrow, levels, left=lo, right=hi) if qrow[-1] > qrow[0] else (lo if t < qrow[0] else hi)
    return float(1 - cdf if op == ">=" else cdf)


def _stage(date, season, sowing_date):
    cal = _load()["calendar"]
    if sowing_date:
        day = (date - pd.Timestamp(sowing_date)).days + 1
        season = season or "Virippu"
    else:
        day = (date.dayofyear - SOW_DOY[season or "Virippu"]) % 365 + 1
    rows = cal[(cal.season == (season or "Virippu")) & (cal.start_day <= day) & (cal.end_day >= day)]
    return rows.stage_name.iloc[0] if len(rows) else None


# approximate extent of Palakkad district; points outside are refused rather than extrapolated
DISTRICT_BOUNDS = {"lat": (10.25, 11.30), "lon": (76.00, 77.00)}


def nearest(lat, lon):
    locs = _load()["locs"]
    km = np.hypot((locs.latitude - lat) * 111.0, (locs.longitude - lon) * 111.0 * np.cos(np.radians(lat)))
    return km.idxmin(), float(km.min())


def forecast(location=None, season=None, sowing_date=None, lat=None, lon=None):
    """Forecast for a verified location, or for any point in the district (lat/lon) using that point's own NWP
    forecasts and elevation with the nearest verified location's climatology."""
    s = _load()
    point = None
    if lat is not None and lon is not None:
        b = DISTRICT_BOUNDS
        if not (b["lat"][0] <= lat <= b["lat"][1] and b["lon"][0] <= lon <= b["lon"][1]):
            raise KeyError(f"({lat}, {lon}) is outside the Palakkad district extent {b}")
        location, dist = nearest(lat, lon)
        point = {"latitude": lat, "longitude": lon, "nearest_verified_location": location, "distance_km": round(dist, 1)}
    elif location not in s["locs"].index:
        raise KeyError(f"unknown location {location!r}; choose from {locations()}")
    loc = s["locs"].loc[location]
    levels = np.array(s["meta"]["quantiles"])
    raw, api_elev = _fetch(lat, lon) if point else _fetch(loc.latitude, loc.longitude)
    f_lat, f_lon = (lat, lon) if point else (loc.latitude, loc.longitude)
    f_elev = api_elev if point and api_elev is not None else loc.elevation_m
    today = pd.Timestamp(dt.date.today())
    raw = raw[[1 <= (d - today).days <= 6 for d in raw.index]]  # trained and verified for lead days 1-6
    X = raw.copy()
    X["lead"] = [(d - today).days for d in raw.index]
    X["doy"] = np.minimum(raw.index.dayofyear, 365)
    X["sin_doy"], X["cos_doy"] = np.sin(2 * np.pi * X.doy / 365), np.cos(2 * np.pi * X.doy / 365)
    X["latitude"], X["longitude"], X["elevation_m"] = f_lat, f_lon, f_elev
    sources = s["meta"]["sources"]
    q = {}
    for v, model in s["models"].items():
        X[f"clim_mean_{v}"] = [s["clim"].loc[(location, d), f"clim_mean_{v}"] for d in X.doy]
        ok = X[[f"{v}_{m}" for m in sources]].notna().all(axis=1).values
        q[v] = np.full((len(X), len(levels)), np.nan)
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
        for ev, (v, op, t) in EVENTS.items():
            if ev in p_direct and not np.isnan(p_direct[ev][k]):
                day["hazards"][ev] = float(p_direct[ev][k])
            elif v in day["quantiles"]:
                day["hazards"][ev] = _prob(q[v][k], levels, t, op)
        stage = _stage(date, season, sowing_date)
        day["rice_stage"] = stage
        day["advice"] = []
        if stage in STAGE_ADVICE:
            ev, msg = STAGE_ADVICE[stage]
            p = day["hazards"].get(ev)
            if p is not None and p >= 0.5:
                day["advice"].append(f"{msg} (probability {p:.0%})")
        days.append(day)
    out = {"location": location, "point": point, "issued": today.date().isoformat(),
           "models_trained_through": s["meta"]["trained_through"], "methods": s["meta"]["deployed"],
           "hazard_methods": {ev: s["meta"].get("event_models", {}).get(ev, "quantiles") for ev in EVENTS},
           "season": season, "sowing_date": sowing_date,
           "days": days}
    try:
        if point is None:  # only verified locations are logged; monitor.py scores them against that location's ERA5
            with open(LOG, "a") as f:
                f.write(json.dumps({k: out[k] for k in ("location", "issued")} | {"days": days}) + "\n")
    except OSError:
        pass  # logging is best-effort; the forecast itself is still returned
    return out


def calendar(season):
    """Rice stage calendar used for the stage-hazard mapping (days counted from sowing)."""
    cal = _load()["calendar"]
    rows = cal[cal.season == season].sort_values("start_day")
    return [{"stage": r.stage_name, "start_day": int(r.start_day), "end_day": int(r.end_day),
             "sensitivity": r.sensitivity_level, "critical_variable": r.critical_variable} for r in rows.itertuples()]


# FAO-56 Table 12 rice Kc (initial 1.05, mid-season 1.20, late 0.90-0.60), assigned per calendar stage
KC_RICE = {"Germination": 1.05, "Vegetative": 1.10, "Flowering": 1.20, "GrainFilling": 1.05, "Maturity": 0.90}


def water_balance(location=None, season=None, sowing_date=None, lat=None, lon=None):
    """Daily crop water use (Kc x FAO-56 ET0 from Open-Meteo) against post-processed median rain, days 1-6."""
    f = forecast(location, season, sowing_date, lat, lon)
    loc = _load()["locs"].loc[f["location"]]
    e_lat, e_lon = (lat, lon) if lat is not None else (loc.latitude, loc.longitude)

    def get_et0():
        r = requests.get(FORECAST_API, timeout=30, params=dict(latitude=e_lat, longitude=e_lon,
                         daily="et0_fao_evapotranspiration", forecast_days=7, timezone="Asia/Kolkata"))
        r.raise_for_status()
        return dict(zip(r.json()["daily"]["time"], r.json()["daily"]["et0_fao_evapotranspiration"]))
    et0 = _cached(("et0", round(float(e_lat), 4), round(float(e_lon), 4)), FETCH_TTL_S, get_et0)
    days = []
    for d in f["days"]:
        e, kc = et0.get(d["date"]), KC_RICE.get(d["rice_stage"])
        rain = d["quantiles"].get("precip", {}).get("p50")
        etc = None if e is None or kc is None else round(e * kc, 2)
        # shortcut: 80% of daily rain counted as effective; replace with a soil-specific model if field data exist
        eff = None if rain is None else round(0.8 * rain, 2)
        days.append({"date": d["date"], "stage": d["rice_stage"], "et0": e, "kc": kc, "etc": etc,
                     "rain_p50": rain, "effective_rain": eff,
                     "deficit": None if etc is None or eff is None else round(max(0.0, etc - eff), 2)})
    return {"location": f["location"], "point": f["point"], "issued": f["issued"], "days": days,
            "method": "ETc = Kc x ET0 (FAO-56); ET0 from Open-Meteo; rain = post-processed median; effective rain = 0.8 x rain"}


def district_overview(season=None):
    """Compact summary for every verified location (fetched in parallel) for the district map."""
    from concurrent.futures import ThreadPoolExecutor

    def one(name):
        try:
            f = forecast(name, season)
        except Exception as e:  # one failing location should not blank the whole map
            return {"location": name, "error": str(e)}
        loc = _load()["locs"].loc[name]
        peak = {ev: max(((d["hazards"].get(ev, 0.0), d["date"]) for d in f["days"]), default=(None, None))
                for ev in EVENTS}
        return {"location": name, "latitude": float(loc.latitude), "longitude": float(loc.longitude),
                "elevation_m": float(loc.elevation_m), "issued": f["issued"],
                "peak_hazards": {ev: {"probability": p, "date": d} for ev, (p, d) in peak.items()},
                "days": [{"date": d["date"], "tmax": d["quantiles"].get("tmax", {}).get("p50"),
                          "precip": d["quantiles"].get("precip", {}).get("p50")} for d in f["days"]]}

    def build():
        with ThreadPoolExecutor(max_workers=6) as pool:
            return list(pool.map(one, locations()))
    rows = _cached(("district", season), 900, build)
    if any("error" in r for r in rows):  # do not keep a partial map for 15 minutes
        _CACHE.pop(("district", season), None)
    return rows

