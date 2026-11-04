"""Field-work decisions from the verified rain probabilities, using the cost-loss rule that research/served.py
verifies at the IMD stations (so the decisions the app shows are the decisions whose track record is published).

For each job, rain above a threshold within the job's window spoils it. The risk is the chance of that rain; the
standard cost-loss rule says: go ahead when the risk is below the cost/loss ratio C/L (the cost of waiting as a share
of what is lost if rain spoils the job), otherwise wait. Levels: "good" = go; "check" = wait if you can (risk above
C/L but under 50%); "avoid" = rain is more likely than not.

The C/L ratios are set from agronomic reasoning, not tuned on data: putting a spray or the drying of harvested grain
off by a day costs little next to losing the spray or wetting the grain (0.3); top-dressing can wait a few days and
a washed-off dose costs the fertiliser (0.2). Two-day risks assume the two days independent, which overstates the
risk when wet days cluster; research/served.py checks how these risks verify.
"""

# job: (rain in mm that spoils it, days that must stay below it, cost/loss ratio)
JOBS = {"spray": (5.0, 1, 0.3), "fertiliser": (35.5, 2, 0.2), "drying": (2.5, 2, 0.3)}
HAZARD_FOR = {5.0: "rain_5", 35.5: "rain_35", 2.5: "rain_2.5"}  # day["hazards"] keys (P(rain >= t) on the 08:30 day)
AVOID_AT = 0.5
SPRAY_WIND_KMH, SPRAY_WIND_AVOID_KMH = 15, 25  # spray drift (general pesticide-application guidance)
DRYING_RH_MIN = 80  # grain dries slowly when afternoon humidity stays at or above this


def level(risk, cl):
    if risk is None:
        return None
    return "good" if risk < cl else "avoid" if risk >= AVOID_AT else "check"


def job_risk(days, k, job):
    """Chance that rain spoils `job` started on day k, and whether its window runs past the forecast."""
    t, n, _ = JOBS[job]
    ps = [days[j]["hazards"].get(HAZARD_FOR[t]) for j in range(k, min(k + n, len(days)))]
    if not ps or any(p is None for p in ps):
        return None, False
    ok = 1.0
    for p in ps:
        ok *= 1 - p
    return 1 - ok, len(ps) < n


def work_windows(days):
    """Per day: a level for each job, its risk, and the reason when wind, humidity or the forecast's end changed it.
    Raw-model wind and humidity (day["wx"]) can only lower a call."""
    out = []
    for k, d in enumerate(days):
        w = {"why": {}, "risk": {}}
        for job, (_, _, cl) in JOBS.items():
            r, partial = job_risk(days, k, job)
            w[job], w["risk"][job] = level(r, cl), (None if r is None else round(r, 3))
            if partial and w[job] == "good":  # the second day lies beyond the six-day forecast
                w[job], w["why"][job] = "check", "beyond_forecast"
        wx = d.get("wx") or {}
        wind = wx.get("wind_morning") or 0
        if w["spray"] in ("good", "check") and wind >= SPRAY_WIND_AVOID_KMH:
            w["spray"], w["why"]["spray"] = "avoid", "windy_morning"
        elif w["spray"] == "good" and wind >= SPRAY_WIND_KMH:
            w["spray"], w["why"]["spray"] = "check", "windy_morning"
        if w["drying"] == "good" and (wx.get("rh_min") or 0) >= DRYING_RH_MIN:
            w["drying"], w["why"]["drying"] = "check", "humid"
        out.append(w)
    return out


def plan(days):
    """For each job: the first good day and the least risky day of the six (what the Today card and alerts say)."""
    out = {}
    for job in JOBS:
        cand = [(d["work"]["risk"][job], d["date"], d["work"].get(job), d["work"]["why"].get(job) == "beyond_forecast")
                for d in days if d.get("work") and d["work"]["risk"].get(job) is not None]
        whole = [c[:3] for c in cand if not c[3]]
        cand = whole or [c[:3] for c in cand]  # a window past day 6 has an understated risk: use it only if nothing else
        if not cand:
            out[job] = None
            continue
        r, date, lvl = min(cand)
        first = next((dt for rr, dt, lv in cand if lv == "good"), None)
        out[job] = {"first_good": first, "least_risk_day": date, "least_risk": r, "least_risk_level": lvl,
                    "cost_loss": JOBS[job][2], "spoiling_rain_mm": JOBS[job][0], "days_needed": JOBS[job][1]}
    return out


def self_check():
    day = lambda r5, r35, r25, **wx: {"date": "d", "hazards": {"rain_5": r5, "rain_35": r35, "rain_2.5": r25}, "wx": wx}
    w = work_windows([day(0.05, 0.01, 0.08), day(0.10, 0.02, 0.10), day(0.6, 0.3, 0.8)])
    assert w[0]["spray"] == "good" and w[0]["fertiliser"] == "good" and w[0]["drying"] == "good", w[0]
    assert abs(w[0]["risk"]["drying"] - (1 - 0.92 * 0.90)) < 1e-9
    assert w[1]["spray"] == "good" and w[1]["drying"] == "avoid" and w[1]["fertiliser"] == "check", w[1]  # next day wet
    assert w[2]["spray"] == "avoid" and w[2]["why"].get("drying") is None
    assert work_windows([day(0.05, 0.0, 0.05)])[0]["drying"] == "check"  # second day beyond the forecast
    assert work_windows([day(0.05, 0.0, 0.05, wind_morning=30)])[0]["spray"] == "avoid"
    assert work_windows([day(0.05, 0.0, 0.05, wind_morning=18)])[0]["spray"] == "check"
    assert work_windows([{"hazards": {}}])[0]["spray"] is None
    days = [dict(day(0.4, 0, 0.5), date="a"), dict(day(0.1, 0, 0.2), date="b")]
    for d, ww in zip(days, work_windows(days)):
        d["work"] = ww
    p = plan(days)
    assert p["spray"]["first_good"] == "b" and p["spray"]["least_risk_day"] == "b"


if __name__ == "__main__":
    self_check()
    print("decisions self-check passed")
