"""GPM IMERG Late: a satellite rain estimate (half-hourly, 0.1 deg), summed over the gauge window RAIN_0830 at every
location (docs/audit/L_daily_ingestion_architecture.md section 3, M section 3). Late is its own product (Early and
Final differ), so it is stored as source 'imerg_late', category satellite_estimate: an estimate, never a gauge, and
scored as a separate reference.

Granules are listed by NASA CMR (public). The Earthdata cloud OPeNDAP service returns only the cells around the study
area, as netCDF-4. Access needs EARTHDATA_TOKEN in .env and, once per account, the GES DISC data archive approved in
Earthdata Login (APPROVE below). Late values are not revised; a reprocessed version would be a new product.

  python -m research.verify.imerg --check    one recent half-hour at Palakkad: tests the token and the approval
"""
import datetime as dt
import io
import math
import os
import sys

import requests

from .. import archive_raw
from . import synop
from . import windows as W

COLLECTION = "C2723754845-GES_DISC"  # GPM_3IMERGHHL version 07: IMERG Late, half-hourly, 0.1 deg
CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"
OPENDAP = "https://opendap.earthdata.nasa.gov/"
APPROVE = "https://urs.earthdata.nasa.gov/approve_app?client_id=e2WVk8Pw6weeLUKZYOxvTQ"  # GES DISC data archive
HALF_HOURS = 48  # in RAIN_0830: 03:00 UTC D to 03:00 UTC D+1
MAX_CELL_DISTANCE = 0.08  # deg; a 0.1 deg cell's centre is at most 0.071 from any point in it
UTC = dt.timezone.utc


def token():
    t = os.getenv("EARTHDATA_TOKEN")
    if not t:
        try:
            from dotenv import dotenv_values
            t = dotenv_values(archive_raw.REPO / ".env").get("EARTHDATA_TOKEN")
        except ImportError:
            t = None
    return (t or "").strip() or None


def pick(entries, start, end):
    """{start time: (OPeNDAP link, file name)} of the CMR granules starting in [start, end); a later product version
    of the same half-hour (V07C after V07B) wins."""
    out = {}
    for e in sorted(entries, key=lambda e: e["title"]):
        t = dt.datetime.fromisoformat(e["time_start"].replace("Z", "+00:00"))
        link = next((x["href"] for x in e.get("links", []) if x.get("href", "").startswith(OPENDAP)), None)
        if start <= t < end and link:
            out[t] = (link, e["title"].split(":")[-1])
    return out


def granules(label):
    """The half-hours of RAIN_0830 labelled `label` that NASA has published so far."""
    start, end = W.bounds("RAIN_0830", label)
    r = requests.get(CMR, params={"collection_concept_id": COLLECTION, "page_size": 100, "sort_key": "start_date",
                                  "temporal": f"{start:%Y-%m-%dT%H:%M:%SZ},{end - dt.timedelta(seconds=1):%Y-%m-%dT%H:%M:%SZ}"},
                     timeout=90)
    r.raise_for_status()
    return pick(r.json()["feed"]["entry"], start, end)


def box(locs):
    """Index ranges (lon, lat) of the IMERG cells around the locations, one cell of margin. Cell i spans
    [-180 + 0.1 i, -180 + 0.1 (i + 1)) in longitude, cell j the same from -90 in latitude."""
    i = [math.floor((lon + 180) / 0.1 + 1e-9) for _, _, lon in locs]
    j = [math.floor((lat + 90) / 0.1 + 1e-9) for _, lat, _ in locs]
    return (min(i) - 1, max(i) + 1), (min(j) - 1, max(j) + 1)


def constraint(ib, jb):
    """DAP4 constraint: precipitation is [time][lon][lat] in IMERG V07."""
    return (f"/Grid/precipitation[0][{ib[0]}:1:{ib[1]}][{jb[0]}:1:{jb[1]}];"
            f"/Grid/lat[{jb[0]}:1:{jb[1]}];/Grid/lon[{ib[0]}:1:{ib[1]}]")


def read(content):
    """(lat, lon, precipitation in mm/h as [lon][lat]) from a netCDF-4 subset."""
    import h5py
    import numpy as np
    found = {}

    def keep(name, obj):  # returns None, so visititems walks every object
        if isinstance(obj, h5py.Dataset):
            found.setdefault(name.rsplit("/", 1)[-1], obj[()] if name.rsplit("/", 1)[-1] != "precipitation" else obj)

    with h5py.File(io.BytesIO(content), "r") as f:
        f.visititems(keep)
        p = found["precipitation"]
        units = p.attrs.get("units", b"")
        units = units.decode() if isinstance(units, bytes) else str(units)
        pr = np.asarray(p[()], float)
    if units != "mm/hr":
        raise ValueError(f"precipitation units {units!r}, expected mm/hr")
    lat, lon = np.asarray(found["lat"], float), np.asarray(found["lon"], float)
    pr = pr[0] if pr.ndim == 3 else pr
    if pr.shape != (len(lon), len(lat)) and pr.shape == (len(lat), len(lon)):
        pr = pr.T
    if pr.shape != (len(lon), len(lat)):
        raise ValueError(f"precipitation shape {pr.shape} does not fit {len(lon)} lon x {len(lat)} lat")
    return lat, lon, pr


def nearest(axis, x):
    i = min(range(len(axis)), key=lambda k: abs(axis[k] - x))
    if abs(axis[i] - x) > MAX_CELL_DISTANCE:
        raise ValueError(f"no IMERG cell near {x} (nearest {axis[i]})")
    return i


def window_total(rates):
    """mm in the window from its 48 half-hourly rates (mm/h), or None unless all are present and valid."""
    rates = list(rates)
    if len(rates) != HALF_HOURS or any(x is None or not x >= 0 for x in rates):  # fill -9999.9 or NaN
        return None
    return round(sum(rates) * 0.5, 3)


def _session(tok):
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {tok}"
    return s


def ingest_imerg(con, days=4, today=None, session=None, find=granules, save=archive_raw.save, locs=None):
    """Store RAIN_0830 from IMERG Late for the last `days` windows whose 48 half-hours are all published (Late comes
    about 14 h after the fact). Every response goes to the raw archive (kind 'imerg_late')."""
    if session is None:
        tok = token()
        if not tok:
            return {"skipped": "no EARTHDATA_TOKEN in .env"}
        session = _session(tok)
    today = today or dt.datetime.now(UTC).date()
    locs = locs or archive_raw.locations()
    ib, jb = box(locs)
    ce = constraint(ib, jb)
    have = {(r[0], r[1]) for r in con.execute(
        "SELECT location_id, label_date FROM weather_observations WHERE source = 'imerg_late'")}
    n = 0
    for k in range(days, 0, -1):
        label = today - dt.timedelta(days=k)
        if all((loc, label.isoformat()) in have for loc, _, _ in locs):
            continue
        gr = find(label)
        if len(gr) < HALF_HOURS:
            continue  # not all published yet; an incomplete window is never stored
        rates, cells, version, ok = {loc: [] for loc, _, _ in locs}, {}, set(), True
        for t in sorted(gr):
            link, name = gr[t]
            params = {"dap4.ce": ce}
            r = session.get(link + ".dap.nc4", params=params, timeout=120)
            save("imerg_late", link + ".dap.nc4", params, r if r.status_code == 200 else None,
                 None if r.status_code == 200 else f"HTTP {r.status_code}", granule=name)
            if r.status_code in (401, 403):
                con.commit()
                return {"skipped": f"Earthdata refused access (HTTP {r.status_code}); approve the GES DISC data archive "
                                   f"once at {APPROVE}", "observations": n}
            if r.status_code != 200:
                ok = False
                break
            lat, lon, pr = read(r.content)
            version.add(name.rsplit(".", 2)[-2])  # e.g. V07C
            for loc, la, lo in locs:
                i, j = nearest(lon, lo), nearest(lat, la)
                cells[loc] = (lat[j], lon[i])
                rates[loc].append(float(pr[i, j]))
        if not ok:
            continue
        s, e = W.bounds("RAIN_0830", label)
        for loc, _, _ in locs:
            x = window_total(rates[loc])
            if x is None or (loc, label.isoformat()) in have:
                continue
            status, flags = synop.qc("precip", x)
            con.execute(
                "INSERT INTO weather_observations (source, source_category, station_id, location_id, variable, unit,"
                " accumulation_window, label_date, period_start_utc, period_end_utc, value, qc_status, qc_flags, revision,"
                " supersedes_id, raw_report_id, decoder_version, retrieval_time_utc) VALUES"
                " ('imerg_late', 'satellite_estimate', ?, ?, 'precip', 'mm', 'RAIN_0830', ?, ?, ?, ?, ?, ?, 1, NULL, NULL, ?, ?)",
                (f"imerg:{loc}@{cells[loc][0]:.2f},{cells[loc][1]:.2f}", loc, label.isoformat(), s.isoformat(timespec="seconds"),
                 e.isoformat(timespec="seconds"), x, status, flags, f"imerg-{'+'.join(sorted(version))}-{W.AGG_VERSION}",
                 dt.datetime.now(UTC).isoformat(timespec="seconds")))
            have.add((loc, label.isoformat()))
            n += 1
        con.commit()
    return {"observations": n}


def check():
    tok = token()
    if not tok:
        print("No EARTHDATA_TOKEN in .env")
        return 1
    label = dt.datetime.now(UTC).date() - dt.timedelta(days=2)
    gr = granules(label)
    if not gr:
        print(f"CMR lists no IMERG Late half-hours for {label}")
        return 1
    link, name = gr[min(gr)]
    locs = archive_raw.locations()
    r = _session(tok).get(link + ".dap.nc4", params={"dap4.ce": constraint(*box(locs))}, timeout=120)
    if r.status_code != 200:
        print(f"HTTP {r.status_code}: {r.text[:200]}")
        print(f"If access is refused, approve the GES DISC data archive once at {APPROVE}")
        return 1
    lat, lon, pr = read(r.content)
    i, j = nearest(lon, 76.65), nearest(lat, 10.78)
    print(f"ok: {name}, {len(gr)} of {HALF_HOURS} half-hours published for {label}; "
          f"Palakkad cell {lat[j]:.2f} N {lon[i]:.2f} E: {pr[i, j]:.2f} mm/h")
    return 0


if __name__ == "__main__":
    sys.exit(check() if "--check" in sys.argv else 0)
