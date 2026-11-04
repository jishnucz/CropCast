/** Home: the one thing to do next, my field at a glance, the week, quick tools and a field report.
 * Data: shared forecast (/api/forecast), current conditions (/api/weather/current), POST /api/farmer/report-crop. */
import { useEffect, useState } from "react";
import { ScanLine, MessageSquare, Droplets, Map, Pencil, AlertTriangle, Phone } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { useToast } from "../components/Toast";
import WeekStrip from "../components/WeekStrip";
import { todayMessage, dayLine, shareMessage, seasonName } from "../utils/forecastText";
import LossReport from "../components/LossReport";
import { NextHours, RainAtField, Radar, WeekGlance, CropWatch, DiseaseRisk, MeasuredRain } from "../components/TodayPanels";
import TodayPlan from "../components/TodayPlan";
import { getJSON } from "../api";
import { API } from "../config";

const ISSUES = ["fine", "flooding", "lodging", "drought", "pest", "disease"];
const TOOLS = [["leaf", ScanLine], ["advisor", MessageSquare], ["planner", Droplets, "tool_water"], ["map", Map]];
const DAY = 86400000;

function Report({ field, location, t }) {
  const toast = useToast();
  const [issue, setIssue] = useState(null);
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try {
      const r = await fetch(`${API}/api/farmer/report-crop`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ location, crop: field.crop, observed_issue: issue, sowing_date: field.sowing || null,
          current_stage: null, variety: field.variety ? `${field.variety} days` : null }),
      });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `server returned ${r.status}`);
      toast.success(t("reportSent"));
      setIssue(null);
    } catch (e) {
      toast.error(t("reportFailed", { why: typeof e.message === "string" ? e.message : "error" }));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("reportTitle")}</h3><p>{t("reportNote")}</p></div></div>
      <div className="panel-body stack" style={{ gap: 12 }}>
        <div className="suggestions" role="group" aria-label={t("reportTitle")}>
          {ISSUES.map((i) => <button key={i} type="button" className="chip" aria-pressed={issue === i} onClick={() => setIssue(i)}>{t(`issue_${i}`)}</button>)}
        </div>
        <div><button className="btn btn-primary" disabled={!issue || busy} onClick={send}>{t("sendReport")}</button></div>
      </div>
    </div>
  );
}

export default function Home({ field, forecast, go, onEditField }) {
  const { t, locale, language, place: placeOf } = useLanguage();
  const { data, error, loading } = forecast;
  const [now, setNow] = useState(null);
  const [hourly, setHourly] = useState(null);
  const [nowMs] = useState(() => Date.now());
  const location = data?.point?.nearest_verified_location || data?.location || field.location;
  const place = field.coords ? t("yourField") : placeOf(field.location);

  useEffect(() => {
    setNow(null);
    getJSON(`/api/weather/current/${encodeURIComponent(location)}`).then((d) => setNow(d?.success ? d : null)).catch(() => {});
  }, [location]);
  useEffect(() => {
    const q = field.coords ? `lat=${field.coords.lat}&lon=${field.coords.lon}` : `location=${encodeURIComponent(field.location)}`;
    getJSON(`/api/weather/hourly?${q}`, { ttl: 900000 }).then(setHourly).catch(() => setHourly(null));
  }, [field.location, field.coords]);

  const fmt = (d, o) => d.toLocaleDateString(locale, o);
  const total = Number(field.variety) || 110;
  const sown = field.sowing ? new Date(field.sowing + "T00:00:00") : null;
  const dayN = sown ? Math.floor((nowMs - sown) / DAY) + 1 : null;
  const stage = data?.days?.[0]?.rice_stage;
  const soon = hourly?.hours?.slice(0, 3) || [];
  const rainSoon = soon.some((h) => (h.rain_chance ?? 0) >= 70);
  const humid = (hourly?.hours || []).slice(0, 12).filter((h) => (h.humidity ?? 0) >= 90 && (h.temp ?? 0) >= 22).length >= 6;
  const later = data ? todayMessage(data, t, locale, language) : null;
  const msg = rainSoon ? { tone: "warn", text: t("rainNowMsg") } : later;

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("todayIn", { place })}</h1>
          <p>{fmt(new Date(nowMs), { weekday: "long", day: "numeric", month: "long" })}{now && `, ${now.temperature.toFixed(0)}°C ${t("rightNow").toLowerCase()}`}</p>
        </div>
      </div>

      {loading && !data && <div className="msg msg-plain">{t("loading")}</div>}
      {error && !data && (
        <div className="msg msg-error"><AlertTriangle size={16} />
          <span>{t("fe_title")} ({error}). {t("fe_hint")} <button className="btn" onClick={() => window.location.reload()}>{t("fe_retry")}</button></span>
        </div>
      )}

      {data && msg && (
        <section className="section">
          <TodayPlan data={data} field={field} location={location} rainSoon={rainSoon}
            shareHref={`https://wa.me/?text=${encodeURIComponent(shareMessage(data, msg, t, locale, language, place))}`} />
          {data.days[0] && <p className="muted" style={{ marginTop: 6 }}>{fmt(new Date(data.days[0].date + "T00:00:00"), { weekday: "long" })}: {dayLine(data.days[0], t)}</p>}
        </section>
      )}

      <section className="section">
        <div className="grid-2">
          <NextHours hourly={hourly} />
          <RainAtField location={location} crop={field.crop} />
        </div>
      </section>

      {data?.disease_risk?.length > 0 && <section className="section"><DiseaseRisk risks={data.disease_risk} crop={data.crop} /></section>}

      {data && <section className="section"><WeekGlance data={data} /></section>}
      <section className="section"><MeasuredRain location={location} coords={field.coords} /></section>

      <section className="section">
        <div className="myfield">
          <div>
            <strong>{t(`crop_${field.crop}`)}{field.crop === "rice" && stage ? `, ${t(stage)}` : ""}</strong>
            <span>
              {field.coords ? `${t("yourField")} (${field.coords.lat}, ${field.coords.lon})` : placeOf(field.location)}
              {field.crop === "rice" && `, ${seasonName(field, t)}`}
              {sown ? `, ${t("sownOn", { date: fmt(sown, { day: "numeric", month: "short" }) })}` : field.crop === "rice" ? `, ${t("usualSowing")}` : ""}
              {field.crop === "rice" && dayN > 0 && dayN <= total + 30 && `, ${t("dayOf", { n: dayN, total })}`}
            </span>
          </div>
          <button className="btn" onClick={onEditField}><Pencil size={16} />{t("change")}</button>
        </div>
        {data && <WeekStrip days={data.days} crop={data.crop} />}
        {data && <div><button className="linkish" onClick={() => go("week")}>{t("week")}: {t("fieldWork").toLowerCase()}, {t("hazardChances").toLowerCase()}</button></div>}
      </section>

      <section className="section">
        <div className="grid-2">
          <CropWatch crop={field.crop} stage={stage} humid={humid} />
          <Radar />
        </div>
      </section>

      <section className="section">
        <div className="section-head"><h2>{t("quickTools")}</h2></div>
        <div className="tools">
          {TOOLS.map(([id, Icon, key]) => (
            <button key={id} className="tool" onClick={() => go(id, id === "planner" ? "water" : null)}>
              <Icon size={22} aria-hidden="true" />
              <strong>{t(`tool_${key ? key.slice(5) : id}`)}</strong>
              <span>{t(`tool_${key ? key.slice(5) : id}Note`)}</span>
            </button>
          ))}
          <a className="tool" href="tel:18001801551">
            <Phone size={22} aria-hidden="true" />
            <strong>{t("kcc_title")}</strong>
            <span>{t("kcc_note")}</span>
            <span className="btn" style={{ marginTop: 6 }}>{t("kcc_call")}</span>
          </a>
        </div>
      </section>

      <section className="section">
        <div className="grid-2">
          <LossReport field={field} location={location} />
          <Report field={field} location={location} t={t} />
        </div>
      </section>
    </>
  );
}
