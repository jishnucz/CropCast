"""Advisor answers that come from the app's own verified forecast: spraying, drying and fertiliser days, rain, heat,
flooding, wind, "is it raining now", how reliable the forecast is, and what a probability means.

Every number comes from nwp_advisory (the same post-processed forecast the app shows); agronomic lines come from
data/crop_weather_advice.csv or say plainly that they are general guidance. Questions in Malayalam are understood
through a small word list and answered in Malayalam for these topics.
"""
import json
import re
from pathlib import Path

import nwp_advisory

ML = re.compile(r"[ഀ-ൿ]")
# Malayalam words -> English cue words, so the same routing handles both languages (common farm words only)
ML_WORDS = {
    "തളി": "spray", "മരുന്ന്": "pesticide", "കീടനാശിനി": "pesticide", "മഴ": "rain", "നാളെ": "tomorrow", "ഇന്ന്": "today",
    "ഉണക്ക": "drying", "വളം": "fertiliser", "യൂറിയ": "urea", "പൊട്ടാഷ്": "potash", "നന": "irrigate", "വെള്ളം": "water",
    "തവിട്ട്": "brown", "പുള്ളി": "spots", "ഇല": "leaves", "മഞ്ഞ": "yellow", "കൊയ്": "harvest", "ചൂട്": "heat",
    "കീട": "pest", "രോഗ": "disease", "തെങ്ങ്": "coconut", "വാഴ": "banana", "നെല്ല്": "rice", "നെല്ലി": "rice",
    "മരച്ചീനി": "tapioca", "കപ്പ": "tapioca", "പച്ചക്കറി": "vegetables", "കാറ്റ്": "wind", "വെള്ളപ്പൊക്കം": "flood",
    "വെള്ളം കെട്ടി": "flooded", "ഇപ്പോൾ": "now", "പെയ്യുന്നുണ്ടോ": "raining", "പെയ്യുമോ": "will rain",
    "വിശ്വസിക്കാമോ": "trust", "കൃത്യത": "accurate", "സാധ്യത": "chance", "വാട്ട": "wilting", "ചീയ": "rot",
    "ഞാറ്റടി": "nursery", "പൂവിട": "flowering", "കതിര": "panicle",
}
PLACE_ML = {  # same names as frontend/src/i18n.js PLACES
    "Alathur": "ആലത്തൂർ", "Attappadi": "അട്ടപ്പാടി", "Chittur": "ചിറ്റൂർ", "Kollengode": "കൊല്ലങ്കോട്", "Kuzhalmannam": "കുഴൽമന്ദം",
    "Malampuzha": "മലമ്പുഴ", "Mannarkad": "മണ്ണാർക്കാട്", "Nenmara": "നെന്മാറ", "Ottapalam": "ഒറ്റപ്പാലം", "Palakkad": "പാലക്കാട്",
    "Pattambi": "പട്ടാമ്പി", "Thrithala": "തൃത്താല", "Thrissur": "തൃശ്ശൂർ", "Coimbatore": "കോയമ്പത്തൂർ"}
WEEKDAY_ML = ["തിങ്കൾ", "ചൊവ്വ", "ബുധൻ", "വ്യാഴം", "വെള്ളി", "ശനി", "ഞായർ"]
LEVEL = {"en": {"good": "good", "check": "uncertain", "avoid": "avoid", None: "no forecast"},
         "ml": {"good": "നല്ലത്", "check": "ഉറപ്പില്ല", "avoid": "ഒഴിവാക്കുക", None: "പ്രവചനമില്ല"}}
WORK_NAME = {"en": {"spray": "Spraying", "drying": "Sun-drying harvested grain", "fertiliser": "Applying fertiliser"},
             "ml": {"spray": "മരുന്ന് തളിക്കൽ", "drying": "കൊയ്ത നെല്ല് ഉണക്കൽ", "fertiliser": "വളമിടൽ"}}
RESULTS = Path(__file__).resolve().parent.parent / "research" / "results" / "metrics.json"


def to_english(q):
    """The question plus English cue words for any Malayalam farm words in it."""
    if not ML.search(q):
        return q
    return q + " " + " ".join(en for ml, en in ML_WORDS.items() if ml in q)


def is_malayalam(q):
    return bool(ML.search(q))


def _any(q, words):
    return any(w in q for w in words)


def route(q):
    """Which forecast topic a (lower-cased, English-cued) question is about, or None."""
    rain_words = ("rain", "shower", "downpour")
    if _any(q, ("raining", "rain")) and _any(q, ("now", "right now", "at the moment", "currently", "raining here")):
        return "rain_now"
    if _any(q, ("reliab", "trust", "accurate", "accuracy", "how good is the forecast", "believe the forecast", "is the forecast correct")):
        return "reliable"
    if "forecast" in q and _any(q, ("change", "changes", "changed", "update")):
        return "change"
    if _any(q, ("probability", "percent", "%", "chance")) and _any(q, ("why", "what does", "mean", "meaning")):
        return "probability"
    if _any(q, ("spray", "pesticide", "fungicide", "insecticide", "weedicide", "herbicide")) and not _any(
            q, ("which", "what to spray", "what should i spray", "dose", "how much", "ml per", "name of", "chemical")):
        return "spray"
    if _any(q, ("dry it", "drying", "dry the", "dry my", "sun dry", "sun-dry", "dry paddy", "dry outside", "dry the grain")):
        return "dry"
    if _any(q, ("fertili", "urea", "manure", "potash", "dap", "top dress", "top-dress")) and _any(
            q, ("rain", "today", "tomorrow", "this week", "when should", "wash", "after appl")) and not _any(
            q, ("which", "how much", "per acre", "per hectare", "dose", "schedule", "kg")):
        return "fertiliser"
    if _any(q, ("wind", "storm", "gust", "cyclone", "lodg")):
        return "wind"
    if _any(q, ("flood", "waterlog", "water-log", "water log", "submerg", "inundat", "under water")):
        return "flood"
    if re.search(r"\d+\s*(°|deg|c\b)", q) or (_any(q, ("heat", "hot ", "too hot", "temperature")) and
                                               _any(q, ("danger", "harm", "damage", "safe", "affect", "problem", "will", "is "))):
        return "heat"
    if _any(q, rain_words) and _any(q, ("tomorrow", "today", "this week", "mm", "how much", "will", "chance", "expected",
                                        "coming", "next", "forecast", "heavy", "more than")):
        return "rain"
    if _any(q, ("can this app", "can you help", "what can you", "can the app", "is this app", "help me with")):
        return "help"
    return None


def _day(iso, lang):
    import datetime as dt
    d = dt.date.fromisoformat(iso)
    return f"{WEEKDAY_ML[d.weekday()]} {d.day}" if lang == "ml" else d.strftime("%a %d %b")


def _pct(p):
    return "–" if p is None else "<5%" if p < 0.05 else ">95%" if p > 0.95 else f"{round(p * 100)}%"


def _work(f, kind, lang):
    lines, good = [], []
    for d in f["days"]:
        w = d.get("work") or {}
        lvl, why = w.get(kind), (w.get("why") or {}).get(kind)
        wet = 1 - d["hazards"].get("dry_day", 1)
        if lang == "ml":
            reason = {"windy_morning": f"രാവിലെ കാറ്റ് (ഏകദേശം {d.get('wx', {}).get('wind_morning') or 0:.0f} കി.മീ./മണിക്കൂർ)",
                      "humid": f"ഈർപ്പം കൂടുതൽ ({d.get('wx', {}).get('rh_min') or 0:.0f}%)"}.get(why, f"മഴ സാധ്യത {_pct(wet)}")
        else:
            reason = {"windy_morning": f"windy morning (about {d.get('wx', {}).get('wind_morning') or 0:.0f} km/h at 6-10 am)",
                      "humid": f"humid afternoon ({d.get('wx', {}).get('rh_min') or 0:.0f}%), grain dries slowly"}.get(
                why, f"chance of rain {_pct(wet)}")
        lines.append(f"- {_day(d['date'], lang)}: **{LEVEL[lang][lvl]}** ({reason})")
        if lvl == "good":
            good.append(_day(d["date"], lang))
    return lines, good


def answer(topic, f, crop, crop_name, location, lang, q, current=None, hourly=None, recent=None):
    """Answer text for a forecast topic. f is nwp_advisory.forecast(...) for the farmer's place and crop."""
    ml = lang == "ml"
    if ml:
        location = PLACE_ML.get(location, location)
    days = f["days"]
    note_src = ("ഈ വിവരം ഞങ്ങൾ പരിശോധിച്ച മഴ സാധ്യതകളിൽ നിന്നാണ്; കാറ്റും ഈർപ്പവും തിരുത്താത്ത മോഡൽ പ്രവചനമാണ്."
                if ml else "From the verified rain probabilities; wind and humidity are the raw model forecast.")
    if topic in ("spray", "dry", "fertiliser"):
        kind = {"spray": "spray", "dry": "drying", "fertiliser": "fertiliser"}[topic]
        lines, good = _work(f, kind, lang)
        head = f"**{WORK_NAME[lang][kind]} — {location}, " + ("അടുത്ത 6 ദിവസം**" if ml else "next six days**")
        if ml:
            best = f"ഏറ്റവും നല്ല ദിവസം: {good[0]}." if good else "ഉറപ്പുള്ള നല്ല ദിവസം ഇല്ല; ചെയ്യണമെങ്കിൽ മഴ സാധ്യത കുറഞ്ഞ ദിവസം അതിരാവിലെ ചെയ്യുക."
            why = {"spray": "മരുന്ന് തളിച്ച് ഒരു ദിവസത്തിനകം മഴ പെയ്താൽ അത് ഒലിച്ചുപോകും; വീണ്ടും തളിക്കേണ്ടി വരും. ഏത് മരുന്ന് എന്നത് കൃഷിഭവൻ നിർദ്ദേശിക്കുന്നത് മാത്രം.",
                   "drying": "ഉണക്കാൻ തുടർച്ചയായി രണ്ട് വരണ്ട ദിവസം വേണം; മഴ നനഞ്ഞാൽ നെല്ല് മുളയ്ക്കുകയോ നിറം മാറുകയോ ചെയ്യാം.",
                   "fertiliser": "വളമിട്ട ഉടനെ കനത്ത മഴ പെയ്താൽ വളം ഒലിച്ചുപോകും."}[kind]
        else:
            best = (f"Best day: **{good[0]}**." if good else
                    "No clearly good day. If you must, pick the day with the lowest rain chance and work early in the morning.")
            why = {"spray": "Rain within a day of spraying washes most of it off, and you would need to spray again. "
                            "Which product to use is for your Krishi Bhavan to advise; this is only about the weather.",
                   "drying": "Drying needs two dry days in a row; grain that gets wet can sprout or discolour. "
                             "Keep a tarpaulin ready.",
                   "fertiliser": "Heavy rain soon after application washes fertiliser away. For the dose and timing by "
                                 "stage, ask \"What fertiliser should I apply?\"."}[kind]
        return "\n".join([head, *lines, "", best, why, "", note_src])

    if topic == "rain":
        m = re.search(r"(\d+)\s*mm", q)
        lines = []
        for d in days:
            h, p50 = d["hazards"], d["quantiles"].get("precip", {}).get("p50")
            wet, heavy, vheavy = 1 - h.get("dry_day", 1), h.get("rain_35"), h.get("heavy_rain_64")
            lines.append(f"- {_day(d['date'], lang)}: " + (
                f"മഴ സാധ്യത {_pct(wet)}, ഏകദേശം {p50:.0f} മി.മീ.; 35 മി.മീ.-ൽ കൂടുതൽ {_pct(heavy)}, 64 മി.മീ.-ൽ കൂടുതൽ {_pct(vheavy)}"
                if ml else f"chance of rain {_pct(wet)}, most likely {p50:.0f} mm; 35.5 mm or more {_pct(heavy)}, "
                           f"64.5 mm or more {_pct(vheavy)}"))
        extra = ""
        if m:
            x = int(m.group(1))
            ev, name = (("dry_day", "1 mm") if x <= 2 else ("rain_35", "35.5 mm") if x <= 45 else ("heavy_rain_64", "64.5 mm"))
            extra = (f"\nഞാൻ 1, 35.5, 64.5 മി.മീ. എന്നീ അളവുകൾക്കാണ് സാധ്യത പറയുന്നത്; {x} മി.മീ.-ന് ഏറ്റവും അടുത്തത് {name}."
                     if ml else f"\nI give chances for 1, 35.5 and 64.5 mm; the closest to {x} mm is {name} (shown above).")
        top = max((d["hazards"].get("rain_35") or 0) for d in days)
        if "heavy" in q and top < 0.2:  # the farmer heard of heavy rain; say plainly what our forecast shows
            extra += (f"\nഞങ്ങളുടെ പ്രവചനത്തിൽ അടുത്ത 6 ദിവസം കനത്ത മഴ കാണുന്നില്ല (35 മി.മീ.+ സാധ്യത പരമാവധി {_pct(top)}). "
                      "IMD മുന്നറിയിപ്പ് വന്നാൽ അത് പാലിക്കുക." if ml else
                      f"\nOur forecast does not show heavy rain in the next six days (35.5 mm or more: at most {_pct(top)}). "
                      "If IMD issues a warning for your district, follow it.")
        window = ""
        if f.get("rain_window") == "0830":
            window = "\nഓരോ ദിവസത്തെ മഴയും അന്ന് രാവിലെ 8:30 മുതൽ പിറ്റേന്ന് 8:30 വരെ." if ml else \
                "\nEach day's rain is from 8:30 am that day to 8:30 am the next."
        return ("**" + (f"{location}-ലെ മഴ, അടുത്ത 6 ദിവസം" if ml else f"Rain in {location}, next six days") + "**\n"
                + "\n".join(lines) + extra + window)

    if topic == "rain_now":
        parts = []
        if current:
            parts.append(f"മോഡൽ പ്രകാരം ഈ മണിക്കൂറിൽ {current.get('rainfall', 0)} മി.മീ." if ml else
                         f"The weather model gives {current.get('rainfall', 0)} mm in the current hour at {location}.")
        if hourly and hourly.get("hours"):
            nxt = hourly["hours"][:3]
            top = max((h.get("rain_chance") or 0) for h in nxt)
            parts.append(f"അടുത്ത 3 മണിക്കൂറിൽ മഴ സാധ്യത {top}% വരെ." if ml else f"Chance of rain in the next 3 hours: up to {top}%.")
        if recent:
            parts.append((f"{recent['station']}-ൽ കഴിഞ്ഞ 3 ദിവസം അളന്ന മഴ: {recent['total_mm']} മി.മീ." if ml else
                          f"Measured at {recent['station']} over the last 3 days: {recent['total_mm']} mm."))
        parts.append("ഇത് മോഡലാണ്, അളവല്ല. ഇപ്പോൾ മഴ എവിടെ എന്ന് അറിയാൻ ഹോം പേജിലെ റഡാർ നോക്കുക, നിങ്ങളുടെ വയലിൽ മഴയുണ്ടെങ്കിൽ ഹോമിൽ അറിയിക്കുക."
                     if ml else "This is a model, not a measurement: for where rain is falling now, look at the IMD "
                                "radar on the Home page, and tap 'Is it raining at your field?' to report it.")
        return "\n".join(parts)

    if topic == "reliable":
        try:
            st = json.loads(RESULTS.read_text(encoding="utf-8"))["vs_station"]
            sc = st["scores"]
            tx, tn = sc["tmax"], sc["tmin"]
            best_raw = min((k for k in tx if k.startswith("raw_") and k not in ("raw_ens",)), key=lambda k: tx[k]["mae"])
            loc_list = ", ".join(st.get("locations", []))
            txt = (f"Checked against the IMD weather station(s) at {loc_list} ({st['period'][0]} to {st['period'][1]}):\n"
                   f"- Daytime high: typically within **{tx['qrnn']['mae']:.1f} °C** (the best raw global model: "
                   f"{tx[best_raw]['mae']:.1f} °C).\n"
                   f"- Night low: typically within **{tn['qrnn']['mae']:.1f} °C**.\n"
                   f"- Rain amounts are harder to forecast than temperature, and very heavy rain (64.5 mm or more) is "
                   f"too rare at the station to prove the warnings work.\n"
                   f"- The likely ranges shown are too narrow at a single field: the real value falls outside the "
                   f"90% range more often than 1 in 10 times.\n\n"
                   f"So: trust the day-to-day picture and the good/avoid days; treat 'uncertain' days as uncertain, "
                   f"and look again the evening before. All checks are on the Accuracy page.")
            if ml:
                txt = (f"IMD കാലാവസ്ഥാ നിലയവുമായി ({loc_list}) താരതമ്യം ചെയ്തപ്പോൾ: പകൽ ചൂട് സാധാരണയായി "
                       f"{tx['qrnn']['mae']:.1f} °C വ്യത്യാസത്തിനുള്ളിൽ (തിരുത്താത്ത മോഡൽ: {tx[best_raw]['mae']:.1f} °C). "
                       "മഴയുടെ അളവ് പ്രവചിക്കാൻ കൂടുതൽ പ്രയാസമാണ്; അതിശക്ത മഴയുടെ മുന്നറിയിപ്പ് ഇനിയും തെളിയിക്കാനായിട്ടില്ല. "
                       "'ഉറപ്പില്ല' എന്ന് കാണിക്കുന്ന ദിവസങ്ങൾ തലേന്ന് വൈകുന്നേരം വീണ്ടും നോക്കുക. എല്ലാ പരിശോധനകളും 'കൃത്യത' പേജിൽ.")
            return txt
        except Exception:
            return ("The forecast's checks against weather stations are on the Accuracy page." if not ml else
                    "പ്രവചനത്തിന്റെ കൃത്യതാ പരിശോധനകൾ 'കൃത്യത' പേജിൽ ഉണ്ട്.")

    if topic == "change":
        return ("പ്രവചനം ദിവസവും പലതവണ പുതുക്കുന്നു; അതിനാൽ സംഖ്യകൾ മാറാം. അടുത്ത ദിവസത്തെ പണി തലേന്ന് വൈകുന്നേരവും "
                "അന്ന് രാവിലെയും നോക്കി തീരുമാനിക്കുക. 'ഉറപ്പില്ല' ദിവസങ്ങളിൽ മാറ്റത്തിന് സാധ്യത കൂടുതലാണ്." if ml else
                "The forecast is rerun several times a day, so the numbers for a day can change, especially 4-6 days "
                "ahead. Decide on field work using the evening-before and same-morning forecast. Days marked "
                "'uncertain' are the ones most likely to change; days 1-2 are the most reliable.")

    if topic == "probability":
        d0 = days[0]
        wet = 1 - d0["hazards"].get("dry_day", 1)
        return ((f"70% മഴ സാധ്യത എന്നാൽ ഇതുപോലുള്ള പ്രവചനമുള്ള 10 ദിവസങ്ങളിൽ ഏകദേശം 7 ദിവസം 1 മി.മീ.-ൽ കൂടുതൽ മഴ "
                 f"പെയ്തു എന്നാണ്; മഴയില്ലാതെ പോകാനും സാധ്യതയുണ്ട്. നാളെ ({_day(d0['date'], lang)}) മഴ സാധ്യത {_pct(wet)}.") if ml else
                (f"A 70% chance of rain means that on days with a forecast like this, rain of 1 mm or more fell on about "
                 f"7 days in 10 in our checks; it can still stay dry. Tomorrow ({_day(d0['date'], lang)}) the chance of "
                 f"rain is {_pct(wet)}. The chances are checked against rain measured at IMD stations (see the Accuracy "
                 f"page); plan on the chance, not on a yes or no."))

    if topic == "heat":
        advice = nwp_advisory._load()["advice"]
        stage = days[0].get("rice_stage") if crop == "rice" else None
        rules = advice[(advice.crop == crop) & advice.hazard.str.startswith("heat") &
                       ((advice.stage == "*") | (advice.stage == (stage or "*")))]
        m = re.search(r"(\d+)\s*(°|deg|c\b)", q)
        chances = "; ".join(f"{_day(d['date'], lang)} {_pct(d['hazards'].get('heat_35'))}" for d in days)
        head = (f"35 °C-ന് മുകളിൽ ചൂടിനുള്ള സാധ്യത: {chances}." if ml else f"Chance of 35 °C or more: {chances}.")
        lines = [head]
        if crop == "rice" and stage == "Flowering":
            lines.append("പൂവിടുന്ന സമയത്ത് 35 °C-ന് മുകളിലുള്ള ചൂട് നെന്മണികൾ പതിരാകാൻ കാരണമാകും." if ml else
                         "At flowering, heat above about 35 °C during the morning flowering hours makes grains empty "
                         "(spikelet sterility). " + (f"{m.group(1)} °C is above that limit." if m and int(m.group(1)) >= 35 else ""))
        for r in rules.itertuples():
            lines.append(f"- {r.advice_ml if ml else r.advice} ({r.source})")
        if crop == "rice" and stage and stage != "Flowering":
            lines.append(f"നിങ്ങളുടെ നെല്ല് ഇപ്പോൾ പൂവിടുന്ന ഘട്ടത്തിലല്ല; ചൂട് ഏറ്റവും അപകടം പൂവിടുമ്പോഴാണ്." if ml else
                         f"Your rice is not at flowering now ({stage}); heat matters most at flowering.")
        return "\n".join(lines)

    if topic in ("flood", "wind"):
        hv = "; ".join(f"{_day(d['date'], lang)} {_pct(d['hazards'].get('heavy_rain_64'))}" for d in days)
        lines = [(f"അതിശക്ത മഴ (64 മി.മീ.+) സാധ്യത: {hv}." if ml else f"Chance of very heavy rain (64.5 mm or more): {hv}.")]
        if topic == "wind":
            g = max(((d.get("wx", {}).get("gust_max") or 0, d["date"]) for d in days), default=(0, None))
            if g[1]:
                lines.append(f"ഏറ്റവും ശക്തമായ കാറ്റ് (മോഡൽ, തിരുത്താത്തത്): {_day(g[1], lang)}-ന് ഏകദേശം {g[0]:.0f} കി.മീ./മണിക്കൂർ." if ml else
                             f"Strongest gusts in the raw model forecast: about {g[0]:.0f} km/h on {_day(g[1], lang)} "
                             "(not corrected or verified).")
            en, mlt = nwp_advisory.WIND_ALERT[crop]
            lines.append((mlt if ml else en).format(g=g[0], day=_day(g[1], lang) if g[1] else ""))
        else:
            lines.append("ഔട്ട്‌ലെറ്റുകൾ തുറന്ന് അധിക വെള്ളം എത്രയും വേഗം ഒഴുക്കിവിടുക; വരമ്പുകൾ ബലപ്പെടുത്തുക. ദിവസങ്ങളോളം വെള്ളത്തിനടിയിലായാലോ "
                         "വിള വീണാലോ 72 മണിക്കൂറിനകം ഇൻഷുറൻസിനായി നഷ്ടം രേഖപ്പെടുത്തുക (14447), കൃഷിഭവനിൽ അറിയിക്കുക." if ml else
                         "Open the outlets and drain the excess water as soon as the channel allows, and strengthen the "
                         "bunds. If the crop was under water for days or has fallen over, record the damage for crop "
                         "insurance within 72 hours (Home > 'Crop damaged? Record it', or call 14447) and tell your "
                         "Krishi Bhavan. After the water goes down, check for disease on the leaves.")
        lines.append("(General agronomic guidance; confirm with your Krishi Bhavan.)" if not ml else
                     "(പൊതുവായ കാർഷിക നിർദ്ദേശം; കൃഷിഭവനിൽ ഉറപ്പുവരുത്തുക.)")
        return "\n".join(lines)

    return None
