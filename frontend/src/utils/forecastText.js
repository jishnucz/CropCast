/** Plain-language helpers shared by the home and week pages. */
export const HAZARDS = ["heavy_rain_64", "rain_35", "heat_35", "heat_36", "dry_day"];

/** Season label for the field: Tamil Nadu names (TNAU) on the Coimbatore side, Kerala names elsewhere. */
export const seasonName = (field, t) => t(`${field.location === "Coimbatore" || field.site?.region === "TN" ? "tn_" : ""}${String(field.season || "").toLowerCase()}`);

/** One plain sentence: crop advice first, then the dry-spell alert, then the spraying call for the first
 * forecast day (lead 1 = tomorrow, so the day is named). */
export function todayMessage(data, t, locale, lang = "en") {
  const first = data.days[0];
  const day = first ? new Date(first.date + "T00:00:00").toLocaleDateString(locale, { weekday: "long" }) : "";
  const advice = data.days.slice(0, 2).flatMap((d) => adviceOf(d, lang));
  if (advice.length) return { tone: "warn", text: advice[0] };
  if (data.alerts?.length) return { tone: "warn", text: alertText(data.alerts[0], lang) };
  const spray = first?.work?.spray;
  if (spray === "avoid") return { tone: "warn", text: t("todaySprayAvoid", { day }) };
  if (spray === "good") return { tone: "good", text: t("todaySprayGood", { day }) };
  if (spray === "check") return { tone: "plain", text: t("todaySprayCheck", { day }) };
  return { tone: "good", text: t("todayAllClear") };
}

/** "33°, 2° warmer than usual; little or no rain" for one day. */
export function dayLine(d, t) {
  const tx = d.quantiles.tmax?.p50, nx = d.normal?.tmax, mm = d.quantiles.precip?.p50;
  const parts = [];
  if (tx != null) {
    const diff = nx != null ? Math.round(tx - nx) : 0;
    parts.push(`${Math.round(tx)}°C, ${diff >= 1 ? t("warmer", { d: diff }) : diff <= -1 ? t("cooler", { d: -diff }) : t("asUsual")}`);
  }
  if (mm != null) parts.push(mm >= 1 ? t("rainLikely", { mm: mm.toFixed(0) }) : t("rainUnlikely"));
  return parts.join("; ");
}

/** Backend advice comes in English and Malayalam; other languages fall back to English. */
export const adviceOf = (d, lang) => (lang === "ml" && d.advice_ml?.length ? d.advice_ml : d.advice) || [];
export const alertText = (a, lang) => (lang === "ml" && a.text_ml) || a.text;
export const riskText = (r, lang) => (lang === "ml"
  ? { title: r.title_ml || r.title, reason: r.reason_ml || r.reason, action: r.action_ml || r.action }
  : { title: r.title, reason: r.reason, action: r.action });

/** Read text aloud with the phone's own voice for the language; returns false when no voice is available. */
export function speak(text, speechLang) {
  try {
    const synth = window.speechSynthesis;
    if (!synth) return false;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/\*\*/g, ""));
    u.lang = speechLang;
    const voice = synth.getVoices().find((v) => v.lang?.toLowerCase().startsWith(speechLang.slice(0, 2)));
    if (voice) u.voice = voice;
    u.rate = 0.9;
    synth.speak(u);
    return true;
  } catch {
    return false;
  }
}

/** Short message for WhatsApp groups: what to do, the next three days, disease warnings, and where it came from. */
export function shareMessage(data, msg, t, locale, lang, place) {
  const fmt = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "short", day: "numeric" });
  const days = data.days.slice(0, 3).map((d) => `${fmt(d.date)}: ${dayLine(d, t)}`);
  const risks = (data.disease_risk || []).filter((r) => r.level === "high").map((r) => `${riskText(r, lang).title}: ${riskText(r, lang).reason}`);
  return [`CropCast, ${place} (${t(`crop_${data.crop}`)})`, msg.text, ...days, ...risks, t("shareFooter")].join("\n");
}
