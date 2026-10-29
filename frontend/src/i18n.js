/** Interface strings in English, Malayalam, Tamil and Hindi. Model output (advice, answers) stays in English. */
const en = {
  appName: "CropCast",
  navForecast: "Forecast", navAssist: "Get help", navPlan: "Plan", navAbout: "About",
  week: "This week", map: "District map", advisor: "Ask the advisor", leaf: "Leaf check", planner: "Farm planner",
  accuracy: "Accuracy", help: "Help and offline", profile: "Profile", signOut: "Sign out",
  location: "Location", myField: "My field", useMyLocation: "Use my location", clearLocation: "Clear",
  season: "Season", virippu: "Virippu (Jun–Sep)", mundakan: "Mundakan (Oct–Jan)", sowingDate: "Sowing date", language: "Language",
  nextSix: "{place}, next six days", yourField: "Your field",
  issued: "Issued {date} from the GFS, ECMWF and ICON runs, corrected for this area.",
  nearest: "Calibrated with {loc}, {km} km away.",
  rightNow: "Right now", temperature: "Temperature", humidity: "Humidity", rainNow: "Rain this hour", soil: "Soil moisture", wind: "Wind",
  whatToDo: "What to do", nothingUrgent: "Nothing urgent this week. No hazard that matters for your crop stage is more likely than not.",
  hazardChances: "Hazard chances", hazardNote: "Highest chance on any of the next six days.",
  tempRange: "Temperature range", tempNote: "Line: most likely value. Bands: likely (25–75%) and possible (5–95%) range.",
  rainOutlook: "Rain outlook", rainNote: "Bar: most likely amount. Whisker: wet outcome (95th percentile).",
  download: "Download CSV", share: "Share on WhatsApp", print: "Print",
  low: "Low", moderate: "Moderate", high: "High", noStage: "Set a sowing date",
  chanceOf: "{p} chance of {what}", mostLikely: "most likely {day}",
  savedCopy: "No connection. Showing the forecast saved on {when}.",
  loading: "Loading today's forecast…",
  heavy_rain_64: "Heavy rain, 64.5 mm or more", rain_35: "Rain of 35.5 mm or more", heat_35: "Daytime heat of 35 °C or more",
  heat_36: "Daytime heat of 36 °C or more", dry_day: "Dry day, under 1 mm",
  s_rain_35: "heavy rain", s_heat_35: "heat", s_heat_36: "heat", s_dry_day: "a dry day",
  Germination: "Germination", Vegetative: "Vegetative", Flowering: "Flowering", GrainFilling: "Grain filling", Maturity: "Maturity",
};

const ml = {
  appName: "CropCast",
  navForecast: "പ്രവചനം", navAssist: "സഹായം", navPlan: "ആസൂത്രണം", navAbout: "വിവരം",
  week: "ഈ ആഴ്ച", map: "ജില്ലാ ഭൂപടം", advisor: "ഉപദേശം ചോദിക്കുക", leaf: "ഇല പരിശോധന", planner: "കൃഷി ആസൂത്രണം",
  accuracy: "കൃത്യത", help: "സഹായവും ഓഫ്‌ലൈനും", profile: "പ്രൊഫൈൽ", signOut: "പുറത്തുകടക്കുക",
  location: "സ്ഥലം", myField: "എന്റെ വയൽ", useMyLocation: "എന്റെ സ്ഥാനം", clearLocation: "മാറ്റുക",
  season: "സീസൺ", virippu: "വിരിപ്പ് (ജൂൺ–സെപ്റ്റം.)", mundakan: "മുണ്ടകൻ (ഒക്ടോ.–ജനു.)", sowingDate: "വിതച്ച തീയതി", language: "ഭാഷ",
  nextSix: "{place}, അടുത്ത ആറ് ദിവസം", yourField: "നിങ്ങളുടെ വയൽ",
  issued: "{date}-ന് GFS, ECMWF, ICON മോഡലുകളിൽ നിന്ന്, ഈ പ്രദേശത്തിനായി തിരുത്തിയത്.",
  nearest: "{km} കി.മീ. അകലെയുള്ള {loc} അടിസ്ഥാനമാക്കി.",
  rightNow: "ഇപ്പോൾ", temperature: "താപനില", humidity: "ആർദ്രത", rainNow: "ഈ മണിക്കൂറിലെ മഴ", soil: "മണ്ണിലെ ഈർപ്പം", wind: "കാറ്റ്",
  whatToDo: "ചെയ്യേണ്ടത്", nothingUrgent: "ഈ ആഴ്ച അടിയന്തരമായി ഒന്നുമില്ല.",
  hazardChances: "കാലാവസ്ഥാ അപകട സാധ്യതകൾ", hazardNote: "അടുത്ത ആറ് ദിവസങ്ങളിലെ ഏറ്റവും ഉയർന്ന സാധ്യത.",
  tempRange: "താപനില പരിധി", tempNote: "വര: ഏറ്റവും സാധ്യതയുള്ള മൂല്യം. പട്ടകൾ: സാധ്യതയുള്ള പരിധി.",
  rainOutlook: "മഴ സാധ്യത", rainNote: "ബാർ: ഏറ്റവും സാധ്യതയുള്ള അളവ്. വര: കനത്ത മഴയുടെ സാധ്യത.",
  download: "CSV ഡൗൺലോഡ്", share: "വാട്ട്സ്ആപ്പിൽ പങ്കിടുക", print: "പ്രിന്റ്",
  low: "കുറവ്", moderate: "ഇടത്തരം", high: "കൂടുതൽ", noStage: "വിതച്ച തീയതി നൽകുക",
  chanceOf: "{what}: {p} സാധ്യത", mostLikely: "{day} ഏറ്റവും സാധ്യത",
  savedCopy: "കണക്ഷനില്ല. {when}-ന് സേവ് ചെയ്ത പ്രവചനം കാണിക്കുന്നു.",
  loading: "ഇന്നത്തെ പ്രവചനം ലഭ്യമാക്കുന്നു…",
  heavy_rain_64: "കനത്ത മഴ, 64.5 മി.മീ. അല്ലെങ്കിൽ കൂടുതൽ", rain_35: "35.5 മി.മീ. അല്ലെങ്കിൽ കൂടുതൽ മഴ", heat_35: "പകൽ ചൂട് 35 °C-ന് മുകളിൽ",
  heat_36: "പകൽ ചൂട് 36 °C-ന് മുകളിൽ", dry_day: "മഴയില്ലാത്ത ദിവസം (1 മി.മീ.-ൽ താഴെ)",
  s_rain_35: "കനത്ത മഴ", s_heat_35: "ചൂട്", s_heat_36: "ചൂട്", s_dry_day: "മഴയില്ലാത്ത ദിവസം",
  Germination: "മുളയ്ക്കൽ", Vegetative: "വളർച്ചാ ഘട്ടം", Flowering: "പൂവിടൽ", GrainFilling: "മണി നിറയൽ", Maturity: "മൂപ്പെത്തൽ",
};

const ta = {
  appName: "CropCast",
  navForecast: "முன்னறிவிப்பு", navAssist: "உதவி", navPlan: "திட்டம்", navAbout: "விவரம்",
  week: "இந்த வாரம்", map: "மாவட்ட வரைபடம்", advisor: "ஆலோசனை கேளுங்கள்", leaf: "இலை பரிசோதனை", planner: "பண்ணை திட்டமிடல்",
  accuracy: "துல்லியம்", help: "உதவி மற்றும் ஆஃப்லைன்", profile: "சுயவிவரம்", signOut: "வெளியேறு",
  location: "இடம்", myField: "என் வயல்", useMyLocation: "என் இருப்பிடம்", clearLocation: "நீக்கு",
  season: "பருவம்", virippu: "விரிப்பு (ஜூன்–செப்.)", mundakan: "முண்டகன் (அக்.–ஜன.)", sowingDate: "விதைப்பு தேதி", language: "மொழி",
  nextSix: "{place}, அடுத்த ஆறு நாட்கள்", yourField: "உங்கள் வயல்",
  issued: "{date} அன்று GFS, ECMWF, ICON மாதிரிகளிலிருந்து, இப்பகுதிக்கு திருத்தப்பட்டது.",
  nearest: "{km} கி.மீ. தொலைவிலுள்ள {loc} அடிப்படையில்.",
  rightNow: "இப்போது", temperature: "வெப்பநிலை", humidity: "ஈரப்பதம்", rainNow: "இந்த மணி நேர மழை", soil: "மண் ஈரம்", wind: "காற்று",
  whatToDo: "செய்ய வேண்டியவை", nothingUrgent: "இந்த வாரம் அவசரமாக எதுவும் இல்லை.",
  hazardChances: "வானிலை அபாய வாய்ப்புகள்", hazardNote: "அடுத்த ஆறு நாட்களில் அதிகபட்ச வாய்ப்பு.",
  tempRange: "வெப்பநிலை வரம்பு", tempNote: "கோடு: அதிக வாய்ப்புள்ள மதிப்பு. பட்டைகள்: சாத்தியமான வரம்பு.",
  rainOutlook: "மழை முன்னோட்டம்", rainNote: "பட்டை: அதிக வாய்ப்புள்ள அளவு. கோடு: கனமழை வாய்ப்பு.",
  download: "CSV பதிவிறக்கு", share: "வாட்ஸ்அப்பில் பகிர்", print: "அச்சிடு",
  low: "குறைவு", moderate: "நடுத்தரம்", high: "அதிகம்", noStage: "விதைப்பு தேதியை அமைக்கவும்",
  chanceOf: "{what}: {p} வாய்ப்பு", mostLikely: "{day} அதிக வாய்ப்பு",
  savedCopy: "இணைப்பு இல்லை. {when} அன்று சேமித்த முன்னறிவிப்பு காட்டப்படுகிறது.",
  loading: "இன்றைய முன்னறிவிப்பு ஏற்றப்படுகிறது…",
  heavy_rain_64: "கனமழை, 64.5 மி.மீ. அல்லது அதிகம்", rain_35: "35.5 மி.மீ. அல்லது அதிக மழை", heat_35: "பகல் வெப்பம் 35 °C அல்லது அதிகம்",
  heat_36: "பகல் வெப்பம் 36 °C அல்லது அதிகம்", dry_day: "மழையில்லா நாள் (1 மி.மீ.க்கு குறைவு)",
  s_rain_35: "கனமழை", s_heat_35: "வெப்பம்", s_heat_36: "வெப்பம்", s_dry_day: "மழையில்லா நாள்",
  Germination: "முளைப்பு", Vegetative: "தழைப் பருவம்", Flowering: "பூக்கும் பருவம்", GrainFilling: "மணி நிரம்புதல்", Maturity: "முதிர்ச்சி",
};

const hi = {
  appName: "CropCast",
  navForecast: "पूर्वानुमान", navAssist: "सहायता", navPlan: "योजना", navAbout: "जानकारी",
  week: "इस सप्ताह", map: "ज़िला नक्शा", advisor: "सलाह पूछें", leaf: "पत्ती जाँच", planner: "खेती योजना",
  accuracy: "सटीकता", help: "सहायता और ऑफ़लाइन", profile: "प्रोफ़ाइल", signOut: "साइन आउट",
  location: "स्थान", myField: "मेरा खेत", useMyLocation: "मेरी लोकेशन लें", clearLocation: "हटाएँ",
  season: "फ़सल मौसम", virippu: "विरिप्पु (जून–सित.)", mundakan: "मुंडकन (अक्टू.–जन.)", sowingDate: "बुवाई की तारीख", language: "भाषा",
  nextSix: "{place}, अगले छह दिन", yourField: "आपका खेत",
  issued: "{date} को GFS, ECMWF और ICON मॉडल से, इस क्षेत्र के लिए सुधारा गया।",
  nearest: "{km} किमी दूर {loc} के आधार पर।",
  rightNow: "अभी", temperature: "तापमान", humidity: "नमी", rainNow: "इस घंटे बारिश", soil: "मिट्टी की नमी", wind: "हवा",
  whatToDo: "क्या करें", nothingUrgent: "इस सप्ताह कुछ भी तत्काल नहीं है।",
  hazardChances: "मौसम जोखिम की संभावना", hazardNote: "अगले छह दिनों में सबसे अधिक संभावना।",
  tempRange: "तापमान सीमा", tempNote: "रेखा: सबसे संभावित मान। पट्टियाँ: संभावित सीमा।",
  rainOutlook: "बारिश का अनुमान", rainNote: "बार: सबसे संभावित मात्रा। रेखा: भारी बारिश की संभावना।",
  download: "CSV डाउनलोड", share: "व्हाट्सऐप पर भेजें", print: "प्रिंट",
  low: "कम", moderate: "मध्यम", high: "अधिक", noStage: "बुवाई की तारीख डालें",
  chanceOf: "{what}: {p} संभावना", mostLikely: "{day} सबसे संभावित",
  savedCopy: "कनेक्शन नहीं है। {when} को सहेजा गया पूर्वानुमान दिखाया जा रहा है।",
  loading: "आज का पूर्वानुमान लोड हो रहा है…",
  heavy_rain_64: "भारी बारिश, 64.5 मिमी या अधिक", rain_35: "35.5 मिमी या अधिक बारिश", heat_35: "दिन का तापमान 35 °C या अधिक",
  heat_36: "दिन का तापमान 36 °C या अधिक", dry_day: "सूखा दिन (1 मिमी से कम)",
  s_rain_35: "भारी बारिश", s_heat_35: "गर्मी", s_heat_36: "गर्मी", s_dry_day: "सूखा दिन",
  Germination: "अंकुरण", Vegetative: "वानस्पतिक वृद्धि", Flowering: "फूल आना", GrainFilling: "दाना भरना", Maturity: "परिपक्वता",
};

export const DICT = { en, ml, ta, hi };
export const LANGS = [["en", "English"], ["ml", "മലയാളം"], ["ta", "தமிழ்"], ["hi", "हिन्दी"]];
export const SPEECH_LANG = { en: "en-IN", ml: "ml-IN", ta: "ta-IN", hi: "hi-IN" };
export const LOCALE = { en: "en-IN", ml: "ml-IN", ta: "ta-IN", hi: "hi-IN" };

export function translate(lang, key, vars) {
  const s = (DICT[lang] && DICT[lang][key]) ?? en[key] ?? key;
  return vars ? s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? "")) : s;
}
