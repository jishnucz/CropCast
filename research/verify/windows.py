"""Accumulation windows (docs/audit/M_verification_engine.md section 3). A forecast and an observation are compared only
when variable, window code and label date are equal; the bounds below make every window explicit in UTC.

A window labelled D covers (start, end] in UTC hours relative to D 00:00 UTC. Hourly values are stamped at the end of
their hour (precipitation is the preceding-hour sum, temperature the instant; Open-Meteo docs), so the stamps t with
start < t <= end are the window's 24 hours.
"""
import datetime as dt

AGG_VERSION = "1"
UTC = dt.timezone.utc
SPANS = {  # window -> (variable, how, start_h, end_h)
    "RAIN_0830": ("precip", "sum", 3, 27),         # 08:30 IST D -> 08:30 IST D+1 (gauges, IMD gridded rain)
    "TMAX_SYNOP12": ("tmax", "max", -12, 12),      # 24 h to 12 UTC (17:30 IST) on D: the SYNOP maximum
    "TMIN_SYNOP03": ("tmin", "min", -21, 3),       # 24 h to 03 UTC (08:30 IST) on D: the SYNOP minimum
    "TMAX_ISTDAY": ("tmax", "max", -5.5, 18.5),    # the IST calendar day (the served temperature product)
    "TMIN_ISTDAY": ("tmin", "min", -5.5, 18.5),
}
INSTANT_HOURS = (3, 12)  # SYNOP reports at 08:30 and 17:30 IST
INSTANT_VARS = {"t2m": ("temperature_2m", "degC"), "rh": ("relative_humidity_2m", "%"),
                "wind": ("wind_speed_10m", "m/s"), "pmsl": ("pressure_msl", "hPa")}
UNITS = {"precip": "mm", "tmax": "degC", "tmin": "degC"}
# windows that may be compared although they differ (served temperature vs the station's report): reported apart
APPROX = {("TMAX_ISTDAY", "TMAX_SYNOP12"): "TEMP_DAY_APPROX", ("TMIN_ISTDAY", "TMIN_SYNOP03"): "TEMP_DAY_APPROX"}


def bounds(window, label):
    """(start, end] of a window labelled with date `label`, as aware UTC datetimes."""
    d0 = dt.datetime(label.year, label.month, label.day, tzinfo=UTC)
    if window.startswith("INST_"):
        h = int(window[5:7])
        return d0 + dt.timedelta(hours=h - 1), d0 + dt.timedelta(hours=h)
    _, _, a, b = SPANS[window]
    return d0 + dt.timedelta(hours=a), d0 + dt.timedelta(hours=b)


def to_utc(times, utc_offset_seconds=0):
    """Open-Meteo local time stamps ('2026-11-04T00:00') -> aware UTC datetimes."""
    off = dt.timedelta(seconds=utc_offset_seconds or 0)
    return [dt.datetime.fromisoformat(t).replace(tzinfo=UTC) - off for t in times]


def aggregate(times_utc, values, window, label):
    """The window's value, or None unless all its hours are present."""
    start, end = bounds(window, label)
    v = [x for t, x in zip(times_utc, values) if start < t <= end]
    need = 1 if window.startswith("INST_") else 24
    if len(v) != need or any(x is None for x in v):
        return None
    if window.startswith("INST_"):
        return float(v[0])
    how = SPANS[window][1]
    return float(sum(v) if how == "sum" else max(v) if how == "max" else min(v))


def derive(times_utc, hourly, windows=tuple(SPANS)):
    """Every complete window value in an hourly series: [(variable, window, label, start, end, value, unit)].
    hourly: {open-meteo variable name: list}; wind is converted from km/h to m/s."""
    if not times_utc:
        return []
    out = []
    first, last = times_utc[0].date() - dt.timedelta(days=1), times_utc[-1].date() + dt.timedelta(days=1)
    labels = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
    for w in windows:
        var, _, _, _ = SPANS[w]
        src = hourly.get("precipitation" if var == "precip" else "temperature_2m")
        if src is None:
            continue
        for d in labels:
            v = aggregate(times_utc, src, w, d)
            if v is not None:
                s, e = bounds(w, d)
                out.append((var, w, d, s, e, v, UNITS[var]))
    for var, (name, unit) in INSTANT_VARS.items():
        src = hourly.get(name)
        if src is None:
            continue
        if var == "wind":
            src = [None if x is None else x / 3.6 for x in src]  # km/h (Open-Meteo default) -> m/s
        for h in INSTANT_HOURS:
            w = f"INST_{h:02d}UTC"
            for d in labels:
                v = aggregate(times_utc, src, w, d)
                if v is not None:
                    s, e = bounds(w, d)
                    out.append((var, w, d, s, e, v, unit))
    return out


def self_check():
    t = to_utc([f"2025-07-{d:02d}T{h:02d}:00" for d in (1, 2, 3) for h in range(24)])
    p = [1.0] * len(t)
    p[t.index(dt.datetime(2025, 7, 2, 3, tzinfo=UTC))] = 10.0  # 02-03 UTC 2 Jul = 07:30-08:30 IST: window of 1 Jul
    temp = [float(i % 24) for i in range(len(t))]                # hour of day as temperature
    got = {(w, d): v for _, w, d, _, _, v, _ in derive(t, {"precipitation": p, "temperature_2m": temp})}
    assert got[("RAIN_0830", dt.date(2025, 7, 1))] == 33.0, got  # 23 x 1 mm + 10 mm, same rule as fetch.rain_0830
    assert ("RAIN_0830", dt.date(2025, 6, 30)) not in got        # incomplete windows are never produced
    assert got[("TMAX_SYNOP12", dt.date(2025, 7, 2))] == 23.0    # 13 UTC 1 Jul .. 12 UTC 2 Jul contains 23 UTC
    assert got[("TMIN_SYNOP03", dt.date(2025, 7, 2))] == 0.0     # 04 UTC 1 Jul .. 03 UTC 2 Jul contains 00 UTC
    assert got[("TMAX_ISTDAY", dt.date(2025, 7, 2))] == 23.0
    w = derive(t, {"wind_speed_10m": [36.0] * len(t)})
    assert all(abs(x[5] - 10.0) < 1e-9 for x in w)               # 36 km/h = 10 m/s
    assert bounds("INST_12UTC", dt.date(2025, 7, 2))[1] == dt.datetime(2025, 7, 2, 12, tzinfo=UTC)
    off = to_utc(["2025-07-02T05:30"], 19800)[0]                 # an IST stamp
    assert off == dt.datetime(2025, 7, 2, 0, 0, tzinfo=UTC)


if __name__ == "__main__":
    self_check()
    print("windows self-check ok")
