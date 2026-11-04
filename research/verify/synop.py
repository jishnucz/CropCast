"""SYNOP (FM-12) reports -> observations with explicit windows and quality flags (audit M sections 3 and 5).

Section 3 (24 h maximum at 12 UTC, minimum and 24 h rain at 03 UTC) uses research.dataset._synop, the decoder behind
the paper (cross-checked against NOAA ISD, research/results/station_sources.json). Section 1 adds the instant
temperature, humidity (from dew point), wind and sea-level pressure at the report hour.
"""
import math

from ..dataset import _synop

DECODER_VERSION = "synop-1"
STATIONS = {"43335": "Palakkad", "43357": "Thrissur", "43321": "Coimbatore"}  # research/config.py STATIONS
LIMITS = {"tmax": (18, 46), "tmin": (10, 32), "t2m": (10, 45), "precip": (0, 500), "rh": (5, 100), "wind": (0, 60),
          "pmsl": (950, 1030)}  # Palakkad, Thrissur, Coimbatore (audit M 5)
KNOT = 0.514444


def _temp(g):
    if len(g) != 5 or g[1] not in "01" or not g[2:].isdigit():
        return None
    return (-1 if g[1] == "1" else 1) * int(g[2:]) / 10


def rh_from(t, td):
    """Magnus formula (coefficients 17.625, 243.04 degC), relative humidity in %."""
    e = lambda x: math.exp(17.625 * x / (243.04 + x))
    return max(0.0, min(100.0, 100 * e(td) / e(t)))


def section1(report):
    """{'t2m', 'rh', 'wind', 'wind_dir', 'pmsl'} from section 1; missing groups are absent."""
    tok = report.replace("=", " ").split()
    if len(tok) < 5 or tok[0] != "AAXX" or "NIL" in tok:
        return {}
    out = {}
    iw = tok[1][4:5]
    nddff = tok[4]
    k = 5
    if len(nddff) == 5 and nddff[1:].isdigit():
        dd, ff = int(nddff[1:3]), int(nddff[3:5])
        if ff == 99 and len(tok) > 5 and tok[5].startswith("00") and tok[5][2:].isdigit():
            ff, k = int(tok[5][2:]), 6
        if iw in "0134":
            out["wind"] = ff * (KNOT if iw in "34" else 1.0)
            if dd not in (0, 99):
                out["wind_dir"] = dd * 10
    end = min([tok.index(s) for s in ("333", "555") if s in tok] or [len(tok)])
    seen = set()
    for g in tok[k:end]:
        if len(g) != 5 or g[0] in seen:
            continue
        seen.add(g[0])
        if g[0] == "1":
            t = _temp(g)
            if t is not None:
                out["t2m"] = t
        elif g[0] == "2":
            if g[1] == "9" and g[2:].isdigit():
                out["rh"] = float(int(g[2:]))
            else:
                td = _temp(g)
                if td is not None and "t2m" in out:
                    out["rh"] = rh_from(out["t2m"], td)
        elif g[0] == "4" and g[1:].isdigit():
            p = int(g[1:]) / 10
            out["pmsl"] = p + 1000 if p < 500 else p
    return out


def observations(time_utc, report):
    """[(variable, window, label_date, value, unit, category)] from one report at `time_utc` (aware datetime)."""
    import datetime as dt
    tmax, tmin, rain = _synop(report)
    day, hh = time_utc.date(), time_utc.hour
    out = []
    if hh == 12 and tmax == tmax:  # NaN-safe
        out.append(("tmax", "TMAX_SYNOP12", day, tmax, "degC", "station_direct"))
    if hh == 3:
        if tmin == tmin:
            out.append(("tmin", "TMIN_SYNOP03", day, tmin, "degC", "station_direct"))
        if rain == rain:  # the 24 h total to 08:30 IST belongs to the rain day that started the morning before
            out.append(("precip", "RAIN_0830", day - dt.timedelta(days=1), rain, "mm", "rain_gauge"))
    if hh in (3, 12) and time_utc.minute == 0:
        units = {"t2m": "degC", "rh": "%", "wind": "m/s", "pmsl": "hPa"}
        for var, val in section1(report).items():
            if var in units:
                out.append((var, f"INST_{hh:02d}UTC", day, float(val), units[var], "station_direct"))
    return out


def qc(variable, value):
    lo, hi = LIMITS.get(variable, (-math.inf, math.inf))
    return ("passed", None) if lo <= value <= hi else ("failed", f"outside {lo}..{hi}")


def self_check():
    import datetime as dt
    r03 = "AAXX 29034 43335 31896 49901 10256 20223 40097 71022 84030 333 10331 20228 58010 555 10328="
    s = section1(r03)
    assert s["t2m"] == 25.6 and abs(s["rh"] - 82.0) < 1.5 and abs(s["pmsl"] - 1009.7) < 1e-9, s
    assert abs(s["wind"] - KNOT) < 1e-9 and "wind_dir" not in s  # 49901: direction variable, 1 knot
    obs = {(v, w, d.isoformat()): x for v, w, d, x, _, _ in observations(dt.datetime(2026, 10, 29, 3, tzinfo=dt.timezone.utc), r03)}
    assert obs[("tmin", "TMIN_SYNOP03", "2026-10-29")] == 22.8 and obs[("precip", "RAIN_0830", "2026-10-28")] == 0.0
    assert ("tmax", "TMAX_SYNOP12", "2026-10-29") not in obs  # the 03 UTC repeat of the maximum is not used here
    assert qc("tmax", 52)[0] == "failed" and qc("precip", 12.0)[0] == "passed"
    assert section1("AAXX 28004 43335 NIL=") == {}


if __name__ == "__main__":
    self_check()
    print("synop self-check ok")
