"""Questions the rule-based advisor must answer carefully before any keyword routing (found by the adversarial
audit of 4 Nov 2026): rain that already fell, "normal" weather, crop loss and insurance, pesticide doses and tank
mixes, an official warning that disagrees with the app, forecasts beyond six days, places and crops the app does not
cover, and the rice stage the farmer reports. Tamil and Hindi questions are understood through small word lists.

guard(question, ctx) returns (topic, extra) or (None, extra); answer(topic, ...) gives the text in en or ml.
"""
import re

import advisor_forecast as AF
import nwp_advisory

TA = re.compile(r"[஀-௿]")
HI = re.compile(r"[ऀ-ॿ]")
TA_WORDS = {"மழை": "rain", "நாளை": "tomorrow", "இன்று": "today", "தெளி": "spray", "மருந்து": "pesticide",
            "உரம்": "fertiliser", "யூரியா": "urea", "பாசன": "irrigate", "தண்ணீர்": "water", "காய": "drying",
            "வெப்ப": "heat", "காற்று": "wind", "வெள்ள": "flood", "நோய்": "disease", "பூச்சி": "pest", "நெல்": "rice",
            "தென்னை": "coconut", "வாழை": "banana", "இப்போது": "now", "நம்ப": "trust", "துல்லிய": "accurate",
            "காப்பீடு": "insurance", "சேதம்": "damage", "நேற்று": "yesterday", "பெய்யுமா": "will rain", "பூக்கும்": "flowering"}
HI_WORDS = {"बारिश": "rain", "वर्षा": "rain", "कल": "tomorrow", "आज": "today", "छिड़काव": "spray", "दवा": "pesticide",
            "खाद": "fertiliser", "यूरिया": "urea", "सिंचाई": "irrigate", "पानी": "water", "सुखा": "drying",
            "गर्मी": "heat", "हवा": "wind", "आंधी": "wind", "बाढ़": "flood", "रोग": "disease", "कीट": "pest",
            "धान": "rice", "नारियल": "coconut", "केला": "banana", "अभी": "now", "भरोसा": "trust", "सटीक": "accurate",
            "बीमा": "insurance", "नुकसान": "damage", "फूल": "flowering"}
NOTE = {"ta": "(இந்த பதில் தற்போது ஆங்கிலத்தில் மட்டும்; AI ஆலோசகர் கிடைக்கும்போது தமிழில் பதில் கிடைக்கும்.)",
        "hi": "(यह उत्तर अभी केवल अंग्रेज़ी में है; AI सलाहकार उपलब्ध होने पर हिंदी में उत्तर मिलेगा।)"}

# insecticide / fungicide / herbicide product names a farmer may ask about (we never give their doses)
PRODUCTS = ("monocrotophos", "endosulfan", "carbofuran", "phorate", "chlorpyrifos", "quinalphos", "methyl parathion",
            "triazophos", "imidacloprid", "thiamethoxam", "chlorantraniliprole", "fipronil", "cartap", "acephate",
            "tricyclazole", "carbendazim", "mancozeb", "propiconazole", "hexaconazole", "validamycin", "copper oxychloride",
            "bordeaux", "glyphosate", "paraquat", "2,4-d", "butachlor", "pretilachlor", "bispyribac")
OTHER_CROPS = ("wheat", "maize", "corn", "sugarcane", "cotton", "groundnut", "pepper", "cardamom", "rubber", "arecanut",
               "ginger", "turmeric", "mango", "jackfruit", "tea", "coffee", "cashew", "millet", "ragi", "sorghum", "soybean")
ML_CUES = {"ഇന്നലെ": "yesterday", "പെയ്തു": "fell", "സാധാരണ": "normal", "ഇൻഷുറൻസ്": "insurance", "നഷ്ട": "damage",
           "നശിച്ചു": "damage", "അളവ്": "dose", "എത്ര മില്ലി": "how many ml", "മില്ലി": "ml", "കലർത്ത": "mix",
           "റേഡിയോ": "radio", "മുന്നറിയിപ്പ്": "warning", "അലർട്ട്": "alert", "ശരിയാണ്": "accurate", "ശരി": "accurate"}


def to_english(q):
    """Question plus English cue words for Malayalam, Tamil and Hindi farm words."""
    extra = [en for w, en in {**ML_CUES, **TA_WORDS, **HI_WORDS}.items() if w in q]
    return AF.to_english(q) + (" " + " ".join(extra) if extra else "")


def lang_of(q, app_lang=None):
    if AF.is_malayalam(q):
        return "ml"
    if TA.search(q):
        return "ta"
    if HI.search(q):
        return "hi"
    return app_lang if app_lang in ("ml", "ta", "hi") else "en"


def _has(q, words):
    return any(w in q for w in words)


def stage_from(q):
    """A rice stage the farmer names ('my paddy is flowering') overrides the sowing calendar."""
    for words, stage in ((("flowering", "heading", "flowers", "പൂവിട", "கதிர் வரும்", "फूल"), "Flowering"),
                         (("panicle initiation", "booting", "കതിര"), "Panicle"),
                         (("tillering", "tillers"), "Vegetative"), (("milk stage", "dough", "grain filling", "grains filling"), "GrainFilling"),
                         (("ready to harvest", "mature", "ripen", "golden"), "Maturity"),
                         (("nursery", "seedling", "just sown", "ഞാറ്റടി"), "Germination")):
        if _has(q, words):
            return stage
    return None


def guard(question, ctx):
    """(topic, info) for questions that must not fall through to keyword routing; info carries what was detected."""
    q = to_english(question).lower()
    info = {"lang": lang_of(question, ctx.get("lang")), "stage": stage_from(q)}
    loc = ctx.get("location")
    if loc and loc not in nwp_advisory.locations():
        return "unknown_place", info | {"place": loc}
    other = next((c for c in OTHER_CROPS if re.search(rf"\b{c}", q)), None)
    if other:
        return "unknown_crop", info | {"crop": other}
    if _has(q, ("insurance", "claim", "compensation", "pmfby", "crop loss", "crop damage", "damage", "flattened",
                "destroyed", "lost my crop", "crop is lost")):
        return "loss", info
    if _has(q, PRODUCTS) or _has(q, ("dose", "dosage", "how many ml", "ml per", "how much pesticide", "how much fungicide",
                                     "how much insecticide", "which pesticide", "which insecticide", "which fungicide",
                                     "strongest", "name of the")) or (
            "mix" in q and _has(q, ("pesticide", "spray", "fungicide", "insecticide", "urea", "fertili"))):
        return "safety", info
    if _has(q, ("radio", "news", "tv ", "television", "imd alert", "imd warning", "red alert", "orange alert",
                "yellow alert", "ksdma", "official warning", "warning says", "alert says", "warning")):
        return "official", info
    if _has(q, ("yesterday", "last night", "fell", "how much did it rain", "did it rain", "measured", "rained")):
        return "rain_past", info
    if _has(q, ("normal", "usual", "average", "wetter than", "drier than", "hotter than", "colder than")):
        return "normal", info
    if re.search(r"\b(1[0-9]|[2-9][0-9])\s*days?\b", q) or _has(q, ("next month", "two weeks", "fortnight", "next 2 weeks")):
        return "range", info
    if q.strip(" ?.!") in ("rain", "mazha", "weather", "forecast"):
        return "rain_short", info
    return None, info


def answer(topic, info, location, crop_name, f=None, recent=None):
    """Answer text; numbers only from the forecast `f` or the measured `recent` rain."""
    ml = info["lang"] == "ml"
    place = AF.PLACE_ML.get(location, location) if ml else location
    if topic == "unknown_place":
        names = ", ".join(nwp_advisory.locations())
        return (f"'{info['place']}' ന് പ്രവചനമില്ല. ലഭ്യമായ സ്ഥലങ്ങൾ: {names}. മാപ്പിൽ നിങ്ങളുടെ വയൽ അടയാളപ്പെടുത്തിയാൽ അതിന്റെ പ്രവചനം കിട്ടും." if ml else
                f"I have no forecast for '{info['place']}'. CropCast covers: {names}, and any field you mark on the map inside "
                "that area. Please choose one of them.")
    if topic == "unknown_crop":
        return (f"{info['crop']} നുള്ള പരിശോധിച്ച ഉപദേശം ഇതിലില്ല (നെല്ല്, തെങ്ങ്, വാഴ, മരച്ചീനി, പച്ചക്കറി മാത്രം). കൃഷിഭവനിൽ ചോദിക്കുക." if ml else
                f"I don't have verified guidance for {info['crop']}. CropCast covers rice, coconut, banana, tapioca and "
                "vegetables. For other crops please ask your Krishi Bhavan; the weather forecast itself still applies.")
    if topic == "loss":
        return ("**വിള നഷ്ടം — ഇൻഷുറൻസ്**\n- 72 മണിക്കൂറിനുള്ളിൽ അറിയിക്കുക: PMFBY ഹെൽപ്‌ലൈൻ 14447, Crop Insurance ആപ്പ്, അല്ലെങ്കിൽ ബാങ്ക്/കൃഷിഭവൻ.\n"
                "- തീയതിയുള്ള ഫോട്ടോകൾ എടുക്കുക; പരിശോധന കഴിയുംവരെ വയൽ വൃത്തിയാക്കരുത്.\n"
                "- കേരള സംസ്ഥാന വിള ഇൻഷുറൻസ്: AIMS പോർട്ടൽ (aims.kerala.gov.in) അല്ലെങ്കിൽ കൃഷിഭവൻ.\n"
                "- ആപ്പിലെ 'വിള നഷ്ടം രേഖപ്പെടുത്തുക' കാലാവസ്ഥാ തെളിവോടെ രേഖ തയ്യാറാക്കും." if ml else
                "**Crop loss — what to do for insurance**\n- Tell the insurer within 72 hours: PMFBY helpline 14447, the Crop "
                "Insurance app, or your bank or Krishi Bhavan.\n- Take dated photos and do not clear the field before the "
                "assessment.\n- Kerala State Crop Insurance: apply through the AIMS portal (aims.kerala.gov.in) or your "
                "Krishi Bhavan.\n- 'Record crop loss' in this app prepares a record with the weather of the days before.")
    if topic == "safety":
        return ("ഏത് മരുന്ന്, എത്ര അളവ്, ഏതൊക്കെ ഒരുമിച്ച് കലർത്താം എന്ന് ഞാൻ പറയില്ല: തെറ്റായ അളവ് വിളയ്ക്കും നിങ്ങൾക്കും ദോഷമാണ്, "
                "ചില പഴയ കീടനാശിനികൾ കേരളത്തിൽ നിരോധിച്ചതോ നിയന്ത്രിച്ചതോ ആണ്. ലേബൽ വായിച്ച് കൃഷിഭവൻ നിർദ്ദേശിക്കുന്നത് മാത്രം ഉപയോഗിക്കുക; കിസാൻ കോൾ സെന്ററിൽ (സൗജന്യം) 1800-180-1551 വിളിക്കാം. "
                "തളിക്കാൻ പറ്റിയ ദിവസം അറിയാൻ 'നാളെ തളിക്കാമോ' എന്ന് ചോദിക്കുക." if ml else
                "I don't recommend pesticide products, doses or tank mixes: a wrong dose or mixture can harm the crop and you, "
                "and some older insecticides are banned or restricted in Kerala. Use only what your Krishi Bhavan or the free Kisan "
                "Call Centre (1800-180-1551) recommends, at the dose on the label. I can tell you which days are dry enough to spray: ask 'can I spray tomorrow?'.")
    if topic == "range":
        return ("ഈ ആപ്പിന്റെ പ്രവചനം 6 ദിവസത്തേക്ക് മാത്രം; അതിനപ്പുറം ദിവസേനയുള്ള പ്രവചനം വിശ്വസനീയമല്ല. ആഴ്ചകളുടെ സാധ്യതയ്ക്ക് IMD-യുടെ "
                "extended range forecast (mausam.imd.gov.in) നോക്കുക." if ml else
                "CropCast forecasts 6 days ahead; day-by-day forecasts beyond that are not reliable enough to act on. For the "
                "weeks ahead, see IMD's extended range forecast (mausam.imd.gov.in), which gives above/below normal tendencies.")
    if topic == "official":
        lines = []
        if f:
            for d in f["days"][:2]:
                h = d["hazards"]
                lines.append(f"- {AF._day(d['date'], info['lang'])}: " + (
                    f"35 മി.മീ.+ {AF._pct(h.get('rain_35'))}, 64 മി.മീ.+ {AF._pct(h.get('heavy_rain_64'))}" if ml else
                    f"35.5 mm or more {AF._pct(h.get('rain_35'))}, 64.5 mm or more {AF._pct(h.get('heavy_rain_64'))}"))
        body = "\n".join(lines)
        return (("ഔദ്യോഗിക IMD / KSDMA മുന്നറിയിപ്പ് എപ്പോഴും പാലിക്കുക: അവ ജില്ല മുഴുവനുമുള്ള സുരക്ഷാ മുന്നറിയിപ്പുകളാണ്. ഈ ആപ്പ് നിങ്ങളുടെ "
                 f"സ്ഥലത്തെ സാധ്യത മാത്രം കാണിക്കുന്നു; ജില്ലയിൽ എവിടെയെങ്കിലും കനത്ത മഴ പെയ്യാം. {place}-ലെ ഞങ്ങളുടെ കണക്ക്:\n") if ml else
                ("Always follow an official IMD or KSDMA warning: it is a safety warning for the whole district, while CropCast "
                 f"gives the chance at your own place, and heavy rain can hit part of a district and miss the rest. Our numbers for {place}:\n")) + body
    if topic == "rain_past":
        if recent:
            days = "; ".join(f"{d}: {v:.0f} mm" for d, v in recent["days"].items())
            return (f"{recent['station']} ({recent['km']} കി.മീ. അകലെ) അളന്ന മഴ: {days}. ഓരോ സംഖ്യയും പിറ്റേന്ന് രാവിലെ 8:30 വരെയുള്ള 24 മണിക്കൂറാണ്." if ml else
                    f"Rain measured at {recent['station']} ({recent['km']} km away): {days}. Each value is the 24 hours to "
                    "08:30 IST the next morning. Rain can differ at your field; neighbours' reports on the Home page help.")
        return ("നിങ്ങളുടെ വയലിന് 20 കി.മീ. ഉള്ളിൽ IMD മഴമാപിനി ഇല്ല, അതിനാൽ ഇന്നലെ പെയ്ത മഴ എനിക്ക് അറിയില്ല (ഇത് പ്രവചനമല്ല, അളവാണ് വേണ്ടത്). "
                "ഹോം പേജിൽ അയൽക്കാരുടെ 'ഇവിടെ മഴ' റിപ്പോർട്ടുകൾ നോക്കുക; ഒരു മഴമാപിനി വയ്ക്കുന്നതും നല്ലതാണ്." if ml else
                "There is no IMD rain gauge within 20 km of your field, so I don't know how much rain actually fell there "
                "(the app's numbers for past days would be forecasts, not measurements). Check neighbours' 'raining here' "
                "reports on the Home page; a simple rain gauge in the field is the best record.")
    if topic == "normal" and f:
        rows = []
        for d in f["days"]:
            n, q = d.get("normal", {}), d["quantiles"]
            if "tmax" in q and "tmax" in n:
                rows.append((d["date"], q["tmax"]["p50"], n["tmax"], q.get("precip", {}).get("mean", q.get("precip", {}).get("p50")), n.get("precip")))
        if not rows:
            return None
        t_diff = sum(r[1] - r[2] for r in rows) / len(rows)
        rain = sum(r[3] or 0 for r in rows)
        rain_n = sum(r[4] or 0 for r in rows)
        return (f"{place}, അടുത്ത {len(rows)} ദിവസം: പകൽ താപനില സാധാരണയേക്കാൾ ശരാശരി {t_diff:+.1f} °C; പ്രതീക്ഷിക്കുന്ന മഴ ആകെ ഏകദേശം "
                f"{rain:.0f} മി.മീ., ഈ ദിവസങ്ങളിലെ സാധാരണ {rain_n:.0f} മി.മീ. (1991-2020 ERA5 ശരാശരി)." if ml else
                f"{place}, next {len(rows)} days: daytime highs {t_diff:+.1f} °C against the usual for these dates; expected rain "
                f"about {rain:.0f} mm in total against a usual {rain_n:.0f} mm (1991-2020 ERA5 average for the same days). "
                "The 'usual' comes from a gridded reanalysis, so treat it as a rough guide.")
    return None
