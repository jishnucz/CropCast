/** "What to do": up to four actions for this field, ranked: alerts, then the farm jobs that fit the crop and stage
 * (from the verified cost-loss decisions in backend/decisions.py), water, and pest scouting. Each says why and how
 * likely. Below: the jobs board for the week, the decisions' track record at IMD stations, and a one-tap
 * "was this useful?" (POST /api/farmer/feedback, no personal data). */
import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Droplets, Bug, Volume2, Share2, ThumbsUp, ThumbsDown } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";
import { API } from "../config";
import { alertText, riskText, speak } from "../utils/forecastText";
import { waterURL, waterNeed } from "./FarmPlanner";
import { WorkBoard } from "./WeekBoards";
import MorningAlerts from "./MorningAlerts";

/** The jobs that matter now: rice by stage (top-dressing at tillering and panicle initiation, drying near harvest). */
export function jobsFor(crop, stage) {
  if (crop !== "rice") return crop === "coconut" ? ["spray", "fertiliser", "drying"] : ["spray", "fertiliser"];
  return ["spray", ...(["Vegetative", "Panicle"].includes(stage) ? ["fertiliser"] : []),
    ...(["GrainFilling", "Maturity"].includes(stage) ? ["drying"] : [])];
}

const pctOf = (r) => Math.max(1, Math.round(r * 100));

export function planItems(data, field, water, t, locale, language, rainSoon) {
  const items = [];
  const dayName = (iso) => (iso === data.days[0]?.date ? t("tp_tomorrow")
    : new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "long" }));
  if (rainSoon) items.push({ tone: "warn", icon: "alert", text: t("rainNowMsg") });
  for (const a of [...(data.alerts || [])].sort((x, y) => (x.kind === "heavy_rain" ? -1 : y.kind === "heavy_rain" ? 1 : 0))) {
    items.push({ tone: "warn", icon: "alert", text: `${t({ strong_wind: "windAlert", heavy_rain: "rainAlert" }[a.kind] || "dryWeek")}. ${alertText(a, language)}` });
  }
  const stage = data.days[0]?.rice_stage;
  for (const job of jobsFor(field.crop, stage)) {
    const p = data.plan?.[job];
    if (!p) continue;
    const name = t(`work_${job}`);
    const r0 = data.days[0]?.work?.risk?.[job];
    if (p.first_good === data.days[0]?.date) {
      items.push({ tone: "good", icon: "ok", job, text: t("tp_good", { job: name, day: dayName(p.first_good), r: pctOf(r0) }) });
    } else if (p.first_good) {
      const r = data.days.find((d) => d.date === p.first_good)?.work?.risk?.[job];
      items.push({ tone: "plain", icon: "wait", job, text: t("tp_wait", { job: name, day: dayName(p.first_good), r: pctOf(r), r0: r0 == null ? "–" : pctOf(r0) }) });
    } else {
      items.push({ tone: "warn", icon: "wait", job, text: t("tp_none", { job: name, day: dayName(p.least_risk_day), r: pctOf(p.least_risk) }) });
    }
  }
  if (water) {
    const need = waterNeed(water);
    items.push(need.short >= 5 ? { tone: "plain", icon: "water", text: t("tp_water", { cm: (need.short / 10).toFixed(1), mm: need.rain.toFixed(0) }) }
      : { tone: "good", icon: "water", text: t("tp_noWater", { mm: need.rain.toFixed(0) }) });
  }
  const high = (data.disease_risk || []).find((r) => r.level === "high");
  if (high) {
    const rt = riskText(high, language);
    items.push({ tone: "warn", icon: "bug", text: t("tp_scout", { name: rt.title, why: rt.reason }) });
  }
  return items.slice(0, 5);
}

const ICON = { alert: AlertTriangle, ok: CheckCircle2, wait: Clock, water: Droplets, bug: Bug };

export default function TodayPlan({ data, field, location, rainSoon, shareHref }) {
  const { t, locale, language, speechLang } = useLanguage();
  const [water, setWater] = useState(null);
  const [record, setRecord] = useState(null);
  const [voted, setVoted] = useState(null);
  const [noVoice, setNoVoice] = useState(false);
  useEffect(() => {
    let live = true;
    getJSON(waterURL(field)).then((w) => live && setWater(w)).catch(() => live && setWater(null));
    return () => { live = false; };
  }, [field.location, field.coords, field.crop, field.season, field.sowing, field.variety, field.stage]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { getJSON("/api/research/track-record", { ttl: 86400000 }).then(setRecord).catch(() => setRecord(null)); }, []);

  const items = planItems(data, field, water, t, locale, language, rainSoon);
  const jobs = [...new Set(items.filter((i) => i.job).map((i) => i.job))];
  const spray = record?.spray;
  const vote = async (useful) => {
    setVoted(useful);
    try {
      await fetch(`${API}/api/farmer/feedback`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item: "today_plan", useful, location, crop: field.crop, lang: language,
          context: items.map((i) => i.icon).join(",") }) });
    } catch { /* feedback is optional; nothing to tell the farmer */ }
  };

  return (
    <div className={`today today-lead today-${items[0]?.tone === "warn" ? "warn" : "good"}`}>
      <h2 style={{ margin: 0 }}>{t("tp_title")}</h2>
      <ul className="plan">
        {items.map((it, i) => {
          const Icon = ICON[it.icon];
          return <li key={i} className={`plan-item plan-${it.tone}`}><Icon size={20} aria-hidden="true" /><span>{it.text}</span></li>;
        })}
      </ul>
      {jobs.length > 0 && <WorkBoard days={data.days} jobs={jobs} showRisk />}
      {spray?.go_ok != null && <span>{t("tp_how", { x: Math.round(spray.go_ok * 10), y: spray.wait_spoiled == null ? "–" : Math.round(spray.wait_spoiled * 10) })}</span>}
      <div className="btn-row" style={{ marginTop: 6 }}>
        <button className="btn" onClick={() => setNoVoice(!speak(items.map((i) => i.text).join(". "), speechLang))}><Volume2 size={16} />{t("listen")}</button>
        {shareHref && <a className="btn" target="_blank" rel="noopener noreferrer" href={shareHref}><Share2 size={16} />{t("shareGroup")}</a>}
        <span className="tp-vote">
          {voted == null ? <>{t("tp_useful")}
            <button className="btn btn-icon" onClick={() => vote(true)} aria-label={t("tp_yes")}><ThumbsUp size={16} /></button>
            <button className="btn btn-icon" onClick={() => vote(false)} aria-label={t("tp_no")}><ThumbsDown size={16} /></button></>
            : t("tp_thanks")}
        </span>
      </div>
      {noVoice && <span>{t("noVoice")}</span>}
      <MorningAlerts field={field} />
    </div>
  );
}
