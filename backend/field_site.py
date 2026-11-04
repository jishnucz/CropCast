"""What the map knows about a farmer's field: elevation and slope, whether it lies low, soil texture, acidity and
stones (ISRIC SoilGrids 2.0, 250 m), and rivers, canals, ponds and rock nearby (OpenStreetMap). Each value says where it
comes from; soil maps are estimates at 250 m and a soil test is always better.

Results are cached on disk for 30 days (fields do not move, but field coordinates are not kept longer than needed).
Every source may fail independently; the rest is still returned.
"""
import json
import math
import threading
import time
from pathlib import Path

import requests

UA = {"User-Agent": "CropCast farm advisory (MTech research project)"}
CACHE = Path(__file__).resolve().parent / "site_cache.json"
_lock = threading.Lock()
ELEVATION = "https://api.open-meteo.com/v1/elevation"
SOILGRIDS_WCS = "https://maps.isric.org/mapserv"
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")

# Seepage + percolation of a puddled, flooded rice field, mm/day. Bouman et al. (2007, Rice: Water management in
# irrigated rice, IRRI) give ~1-5 mm/day for heavy clay up to 25-30 mm/day for sandy and sandy loam soils; the classes in
# between are interpolated, so they are estimates (shortcut: replace with a field measurement where one exists).
PERCOLATION = {"clay": (1, 5), "silty clay": (2, 6), "sandy clay": (3, 8), "clay loam": (3, 8), "silty clay loam": (3, 8),
               "sandy clay loam": (5, 12), "loam": (5, 12), "silt loam": (5, 12), "silt": (5, 12),
               "sandy loam": (10, 25), "loamy sand": (15, 30), "sand": (20, 30)}


def texture(sand, clay):
    """USDA soil texture class from sand and clay (% by mass); silt is the rest."""
    silt = 100 - sand - clay
    if silt + 1.5 * clay < 15:
        return "sand"
    if silt + 2 * clay < 30:
        return "loamy sand"
    if clay >= 40:
        return "silty clay" if silt >= 40 else "clay" if sand <= 45 else "sandy clay"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 27:
        return "clay loam" if sand > 20 else "silty clay loam"
    if clay >= 20 and sand > 45 and silt < 28:
        return "sandy clay loam"
    if clay >= 7 and silt < 50 and sand <= 52:
        return "loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if silt >= 50:
        return "silt loam"
    return "sandy loam"


def _km(lat1, lon1, lat2, lon2):
    return 6371.0 * 2 * math.asin(math.sqrt(math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(math.radians(lat1)) *
                                            math.cos(math.radians(lat2)) * math.sin(math.radians(lon2 - lon1) / 2) ** 2))


def _terrain(lat, lon):
    """Elevation, slope (from points 100 m away) and height relative to the ground within 500 m (negative = low-lying)."""
    d1, d5 = 100 / 111000, 500 / 111000
    c = math.cos(math.radians(lat))
    pts = [(lat, lon), (lat + d1, lon), (lat - d1, lon), (lat, lon + d1 / c), (lat, lon - d1 / c)]
    pts += [(lat + d5 * math.sin(a), lon + d5 * math.cos(a) / c) for a in [k * math.pi / 4 for k in range(8)]]
    r = requests.get(ELEVATION, timeout=20, headers=UA, params={"latitude": ",".join(f"{p[0]:.5f}" for p in pts),
                                                                "longitude": ",".join(f"{p[1]:.5f}" for p in pts)})
    r.raise_for_status()
    e = r.json()["elevation"]
    slope = math.hypot((e[1] - e[2]) / 200, (e[3] - e[4]) / 200) * 100
    ring = sum(e[5:]) / len(e[5:])
    return {"elevation_m": round(e[0]), "slope_pct": round(slope, 1), "relative_height_m": round(e[0] - ring, 1),
            "source": "Open-Meteo elevation (Copernicus 90 m DEM)"}


def _soil_value(prop, lat, lon, depth="0-5cm"):
    """Median of the SoilGrids cells within ~450 m (cells without data, e.g. towns and water, are skipped)."""
    from io import BytesIO
    import numpy as np
    from PIL import Image
    d = 0.004
    r = requests.get(SOILGRIDS_WCS, timeout=60, headers=UA, params=[
        ("map", f"/map/{prop}.map"), ("SERVICE", "WCS"), ("VERSION", "2.0.1"), ("REQUEST", "GetCoverage"),
        ("COVERAGEID", f"{prop}_{depth}_mean"), ("FORMAT", "image/tiff"),
        ("SUBSET", f"long({lon - d:.5f},{lon + d:.5f})"), ("SUBSET", f"lat({lat - d:.5f},{lat + d:.5f})"),
        ("SUBSETTINGCRS", "http://www.opengis.net/def/crs/EPSG/0/4326"),
        ("OUTPUTCRS", "http://www.opengis.net/def/crs/EPSG/0/4326"), ("SCALESIZE", "long(9),lat(9)")])
    r.raise_for_status()
    a = np.array(Image.open(BytesIO(r.content))).astype(float)
    a = a[a > 0]
    return float(np.median(a)) if a.size else None


def _soil(lat, lon):
    v = {p: _soil_value(p, lat, lon) for p in ("clay", "sand", "cfvo", "phh2o")}
    if v["clay"] is None or v["sand"] is None:
        return None
    clay, sand = v["clay"] / 10, v["sand"] / 10  # g/kg -> %
    out = {"clay_pct": round(clay), "sand_pct": round(sand), "silt_pct": round(100 - clay - sand),
           "texture": texture(sand, clay),
           "stones_pct": None if v["cfvo"] is None else round(v["cfvo"] / 10),  # cm3/dm3 -> % by volume
           "ph": None if v["phh2o"] is None else round(v["phh2o"] / 10, 1),
           "source": "ISRIC SoilGrids 2.0 (250 m estimate, top 5 cm)"}
    return out


def _osm(lat, lon):
    q = f"""[out:json][timeout:25];(
      way(around:2000,{lat},{lon})["waterway"~"^(river|canal|stream|drain|ditch)$"];
      way(around:2000,{lat},{lon})["natural"="water"];relation(around:2000,{lat},{lon})["natural"="water"];
      way(around:400,{lat},{lon})["natural"~"^(bare_rock|scree|cliff)$"];way(around:400,{lat},{lon})["landuse"="quarry"];
      node(around:400,{lat},{lon})["natural"~"^(rock|stone)$"];);out tags geom 150;"""
    for i, url in enumerate(OVERPASS):  # the public servers rate-limit; try the mirror before giving up
        try:
            r = requests.post(url, data={"data": q}, timeout=40, headers=UA)
            r.raise_for_status()
            break
        except requests.RequestException:
            if i == len(OVERPASS) - 1:
                raise
    water, rock = {}, []
    for el in r.json().get("elements", []):
        pts = [(g["lat"], g["lon"]) for g in el.get("geometry") or [] if g] or               ([(el["lat"], el["lon"])] if el.get("lat") is not None else [])
        if not pts:
            continue
        t = el.get("tags", {})
        m = round(min(_km(lat, lon, a, b) for a, b in pts) * 1000)  # to the nearest bank, not the middle
        kind = t.get("waterway") or (t.get("water") or ("reservoir" if t.get("landuse") == "reservoir" else "pond")
                                     if t.get("natural") == "water" else None)
        if kind:
            kind = {"ditch": "drain", "lake": "lake", "basin": "pond", "oxbow": "pond"}.get(kind, kind)
            if kind not in water or m < water[kind]["distance_m"]:
                water[kind] = {"kind": kind, "name": t.get("name"), "distance_m": m}
        elif t.get("natural") in ("bare_rock", "scree", "cliff", "rock", "stone") or t.get("landuse") == "quarry":
            rock.append({"kind": t.get("natural") or "quarry", "distance_m": m})
    return {"water": sorted(water.values(), key=lambda w: w["distance_m"]), "rock": sorted(rock, key=lambda x: x["distance_m"])[:3],
            "source": "OpenStreetMap (community map; small ponds and channels may be missing)"}


def derive(terrain, soil, osm):
    """Plain-language consequences for the farm, each with its reason."""
    notes, d = [], {}
    if soil:
        d["percolation_mm_day"] = PERCOLATION.get(soil["texture"])
        d["drainage"] = ("slow" if soil["texture"] in ("clay", "silty clay", "sandy clay") else
                         "fast" if soil["texture"] in ("sand", "loamy sand", "sandy loam") else "moderate")
        if soil.get("ph") is not None and soil["ph"] < 5.5:
            notes.append({"id": "acidic", "text": f"Soil is likely acidic (pH about {soil['ph']}): lime as your soil test card says, "
                                                  "two weeks before fertiliser (KAU Package of Practices)."})
        if d["drainage"] == "fast":
            notes.append({"id": "leaky", "text": "Sandy soil loses water fast: irrigate little and often, and split fertiliser into more doses."})
        if d["drainage"] == "slow":
            notes.append({"id": "heavy", "text": "Heavy clay drains slowly: keep field channels open before heavy rain."})
    stones = soil.get("stones_pct") if soil else None
    rocky = (stones is not None and stones >= 15) or bool(osm and osm["rock"])
    d["rocky"] = rocky
    if rocky:
        why = f"about {stones}% stones in the soil map" if stones is not None and stones >= 15 else "rock or a quarry mapped nearby"
        notes.append({"id": "rocky", "text": f"Stony or rocky ground ({why}): it holds less water, so dry spells hurt sooner."})
    near = {w["kind"]: w["distance_m"] for w in (osm or {}).get("water", [])}
    stream = min((near[k] for k in ("river", "stream") if k in near), default=None)
    low = terrain and terrain["relative_height_m"] <= -2
    d["flood_exposure"] = "higher" if low and stream is not None and stream <= 500 else "normal"  # low AND near a stream
    if d["flood_exposure"] == "higher":
        notes.append({"id": "flood", "text": "Your field lies low near a river or stream: in heavy rain it may flood first; "
                                             "clear drains early and keep seed and fertiliser above flood level."})
    if terrain and terrain["slope_pct"] >= 8:
        notes.append({"id": "slope", "text": f"Sloping land (about {terrain['slope_pct']:.0f}%): heavy rain washes soil and "
                                             "fertiliser downhill; use contour bunds or mulch."})
    src = [k for k in ("canal", "river", "stream", "pond", "reservoir", "lake") if k in near and near[k] <= 1000]
    d["water_sources_within_1km"] = src
    if osm is not None and not src:
        notes.append({"id": "nowater", "text": "No canal, river or pond is mapped within 1 km: plan for wells or rain-fed farming."})
    return d, notes


CACHE_DAYS = 30  # privacy: a looked-up field location is forgotten after this (audit Q, risk 11)


def _cache():
    """Cached sites younger than CACHE_DAYS (entries without a time stamp, from before expiry existed, count as old)."""
    try:
        c = json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {k: v for k, v in c.items() if time.time() - v.get("cached_at", 0) < CACHE_DAYS * 86400}


def site(lat, lon):
    key = f"{lat:.4f},{lon:.4f}"
    with _lock:
        hit = _cache().get(key)
    if hit and all(hit.get(k) is not None for k in ("terrain", "soil", "osm")):
        return hit
    out = {"latitude": lat, "longitude": lon, "errors": {}}
    for name, fn in (("terrain", _terrain), ("soil", _soil), ("osm", _osm)):
        try:
            out[name] = (hit or {}).get(name) or fn(lat, lon)
        except Exception as e:  # each source is optional
            out[name] = None
            out["errors"][name] = f"{type(e).__name__}"
    out["derived"], out["notes"] = derive(out["terrain"], out["soil"], out["osm"])
    if not out["errors"]:
        with _lock:
            c = _cache()  # expired entries are dropped on every write
            c[key] = out | {"cached_at": time.time()}
            CACHE.write_text(json.dumps(c, indent=0), encoding="utf-8")
    return out


def polygon_area_ha(points):
    """Area of a field boundary [[lat, lon], ...] in hectares (spherical excess on a small polygon)."""
    if len(points) < 3:
        return 0.0
    R = 6371008.8
    s = 0.0
    for (la1, lo1), (la2, lo2) in zip(points, points[1:] + points[:1]):
        s += math.radians(lo2 - lo1) * (2 + math.sin(math.radians(la1)) + math.sin(math.radians(la2)))
    return abs(s * R * R / 2) / 10000


def self_check():
    assert texture(40, 40) == "clay" and texture(65, 10) == "sandy loam" and texture(90, 5) == "sand"
    assert texture(40, 20) == "loam" and texture(30, 30) == "clay loam" and texture(10, 30) == "silty clay loam"
    # a 100 m x 100 m square near Palakkad is 1 ha
    d = 100 / 111195
    sq = [[10.775, 76.65], [10.775 + d, 76.65], [10.775 + d, 76.65 + d / math.cos(math.radians(10.775))],
          [10.775, 76.65 + d / math.cos(math.radians(10.775))]]
    assert abs(polygon_area_ha(sq) - 1.0) < 0.01, polygon_area_ha(sq)
    dd, notes = derive({"elevation_m": 80, "slope_pct": 1, "relative_height_m": -3},
                       {"texture": "clay", "ph": 5.0, "stones_pct": 2},
                       {"water": [{"kind": "river", "distance_m": 300}], "rock": []})
    assert dd["flood_exposure"] == "higher" and {n["id"] for n in notes} >= {"acidic", "flood", "heavy"}
