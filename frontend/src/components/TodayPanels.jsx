/** Panels for today and this week on the home page: next 24 hours, rain at my field, IMD radar, week at a glance
 * and what to watch for. Data: /api/weather/hourly, /api/farmer/crop-reports, /api/farmer/practices, the forecast. */
import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { useToast } from "./Toast";
import { getJSON } from "../api";
import { API } from "../config";
import { riskText } from "../utils/forecastText";

const hhmm = (iso) => iso.slice(11, 16);

/** Rain amount (bar height) and chance (bar strength) for each of the next 24 hours. */
export function NextHours({ hourly }) {
  const { t } = useLanguage();
  if (!hourly?.hours?.length) return null;
  const hs = hourly.hours;
  const maxMm = Math.max(2, ...hs.map((h) => h.rain_mm ?? 0));
  const first = hs.find((h) => (h.rain_chance ?? 0) >= 60);
  const top = hs.reduce((b, h) => ((h.rain_chance ?? 0) > (b.rain_chance ?? -1) ? h : b), hs[0]);
  const now = hs[0];
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("next24")}</h3><p>{t("next24Note")}</p></div></div>
      <div className="panel-body stack" style={{ gap: 10 }}>
        <p className="lead-line">
          {first ? t("rainLikelyFrom", { time: hhmm(first.time), p: first.rain_chance }) : t("noRain24", { p: top.rain_chance ?? 0, time: hhmm(top.time) })}{" "}
          <span className="muted">{t("rainNowLine", { p: now.rain_chance ?? 0, mm: (now.rain_mm ?? 0).toFixed(1) })}</span>
        </p>
        <div className="hours" role="img" aria-label={hs.map((h) => `${hhmm(h.time)} ${h.rain_chance}% ${h.rain_mm} mm`).join(", ")}>
          {hs.map((h, i) => (
            <div className="hour" key={h.time}>
              <div className="hour-bar"><i style={{ height: `${Math.max(3, ((h.rain_mm ?? 0) / maxMm) * 100)}%`, opacity: 0.25 + 0.75 * ((h.rain_chance ?? 0) / 100) }} /></div>
              <span>{i % 3 === 0 ? hhmm(h.time).slice(0, 2) : ""}</span>
            </div>
          ))}
        </div>
        <div className="legend-row"><span>{t("barsNote")}</span></div>
      </div>
    </div>
  );
}

/** One-tap "is it raining here?" report, and how many nearby farmers reported rain in the last 3 hours. */
export function RainAtField({ location, crop }) {
  const { t, place } = useLanguage();
  const toast = useToast();
  const [sent, setSent] = useState(false);
  const [near, setNear] = useState(null);
  useEffect(() => {
    getJSON(`/api/farmer/crop-reports?location=${encodeURIComponent(location)}&days=1`, { ttl: sent ? 0 : 60000 })
      .then((rs) => {
        const cutoff = Date.now() - 3 * 3600 * 1000;
        setNear(rs.filter((r) => /^rain_(light|heavy)$/.test(r.observed_issue || "") && Date.parse(r.timestamp) >= cutoff).length);
      }).catch(() => setNear(null));
  }, [location, sent]);
  const send = async (issue) => {
    try {
      const r = await fetch(`${API}/api/farmer/report-crop`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ location, crop, observed_issue: issue }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `server returned ${r.status}`);
      setSent(true);
      toast.success(t("rainThanks"));
    } catch (e) {
      toast.error(t("reportFailed", { why: e.message }));
    }
  };
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("rainAtField")}</h3><p>{t("rainAtFieldNote")}</p></div></div>
      <div className="panel-body stack" style={{ gap: 12 }}>
        <div className="btn-row">
          {[["rain_none", "rainNone"], ["rain_light", "rainLight"], ["rain_heavy", "rainHeavy"]].map(([k, label]) => (
            <button key={k} className="btn" disabled={sent} onClick={() => send(k)}>{t(label)}</button>
          ))}
        </div>
        {near != null && <p className="muted">{near > 0 ? t("rainReportsNear", { n: near, place: place(location) }) : t("rainReportsNone", { place: place(location) })}</p>}
      </div>
    </div>
  );
}

/** IMD Doppler weather radar at Kochi: observed rain now, not a forecast. */
export function Radar() {
  const { t } = useLanguage();
  const [failed, setFailed] = useState(false);
  const [stamp] = useState(() => Math.floor(Date.now() / 600000)); // new image every 10 minutes
  const page = "https://mausam.imd.gov.in/responsive/radar.php";
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("radar")}</h3><p>{t("radarNote")}</p></div>
        <a className="btn btn-quiet" href={page} target="_blank" rel="noopener noreferrer">{t("openRadar")}<ExternalLink size={14} /></a></div>
      <div className="panel-body">
        {failed ? <p className="muted">{t("radarFail")}</p> : (
          <img className="radar" src={`https://mausam.imd.gov.in/Radar/caz_koc.gif?t=${stamp}`} alt={t("radar")}
            loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
        )}
      </div>
    </div>
  );
}

/** Four numbers for the week: rain against usual, hottest day, dry days, the best spraying day. */
export function WeekGlance({ data }) {
  const { t, locale } = useLanguage();
  const days = data?.days || [];
  if (!days.length) return null;
  const day = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "long" });
  const rain = days.reduce((s, d) => s + (d.quantiles.precip?.p50 ?? 0), 0);
  const usual = days.reduce((s, d) => s + (d.normal?.precip ?? 0), 0);
  const hot = days.reduce((b, d) => ((d.quantiles.tmax?.p50 ?? -99) > (b.quantiles.tmax?.p50 ?? -99) ? d : b), days[0]);
  const dry = days.filter((d) => (d.hazards.dry_day ?? 0) >= 0.7).length;
  const spray = days.find((d) => d.work?.spray === "good");
  return (
    <div className="glance">
      <div><span>{t("glanceRain")}</span><strong>{rain.toFixed(0)} mm</strong><small>{t("glanceRainNote", { mm: usual.toFixed(0) })}</small></div>
      <div><span>{t("glanceHot")}</span><strong>{hot.quantiles.tmax ? `${Math.round(hot.quantiles.tmax.p50)}°C` : "–"}</strong><small>{day(hot.date)}</small></div>
      <div><span>{t("glanceDry")}</span><strong>{dry}</strong><small>{t("glanceDryNote", { n: days.length })}</small></div>
      <div><span>{t("glanceSpray")}</span><strong>{spray ? day(spray.date) : t("glanceSprayNone")}</strong><small>{t("work_spray")}</small></div>
    </div>
  );
}

/** Pests and diseases to look for: rice by its stage, other crops their main problems. */
export function CropWatch({ crop, stage, humid }) {
  const { t } = useLanguage();
  const [rows, setRows] = useState(null);
  useEffect(() => {
    const q = new URLSearchParams({ crop, ...(crop === "rice" && stage ? { stage } : {}) });
    getJSON(`/api/farmer/practices?${q}`, { ttl: 3600000 }).then(setRows).catch(() => setRows([]));
  }, [crop, stage]);
  if (!rows?.length) return null;
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("watchTitle", { crop: t(`crop_${crop}`).toLowerCase() })}</h3><p>{t("watchNote")}</p></div></div>
      <div className="panel-body stack" style={{ gap: 6 }}>
        {humid && <div className="msg msg-warn">{t("humidNote")}</div>}
        {rows.slice(0, 6).map((r) => (
          <details className="watch" key={r.id}>
            <summary><span className={`tag ${r.kind === "disease" ? "tag-caution" : "tag-heat"}`}>{t(r.kind === "disease" ? "disease" : "pest")}</span> <strong>{r.title}</strong></summary>
            <p>{r.text}</p>
            <p className="muted">{r.source}</p>
          </details>
        ))}
      </div>
    </div>
  );
}

/** Pests and diseases this week's weather favours for the crop (backend disease_risk, KAU bulletin triggers). */
export function DiseaseRisk({ risks, crop }) {
  const { t, language } = useLanguage();
  if (!risks?.length) return null;
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("riskTitle", { crop: t(`crop_${crop}`).toLowerCase() })}</h3><p>{t("riskNote")}</p></div></div>
      <div className="panel-body stack" style={{ gap: 10 }}>
        {risks.map((r) => {
          const x = riskText(r, language);
          return (
            <div className={`risk-item risk-item-${r.level}`} key={r.id}>
              <div className="risk-top"><span className={`tag ${r.level === "high" ? "tag-heat" : "tag-caution"}`}>{t(r.level === "high" ? "scoutNow" : "watchLevel")}</span><strong>{x.title}</strong></div>
              <p>{x.reason}. {x.action}</p>
              <p className="muted">{r.source}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Rain measured at the nearest IMD station over the last 30 days (Ogimet SYNOP): has it really been wet or dry? */
export function MeasuredRain({ location, coords }) {
  const { t, locale, place } = useLanguage();
  const [d, setD] = useState(undefined);
  useEffect(() => {
    const q = coords ? `lat=${coords.lat}&lon=${coords.lon}` : `location=${encodeURIComponent(location)}`;
    getJSON(`/api/weather/recent?${q}&days=30`, { ttl: 3600000 }).then((x) => setD(x.recent)).catch(() => setD(null));
  }, [location, coords]);
  if (d === undefined) return null;
  if (!d) return <div className="panel"><div className="panel-body muted">{t("measuredNone")}</div></div>;
  const days = Object.entries(d.days);
  const max = Math.max(10, ...days.map(([, v]) => v));
  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("measuredTitle")}</h3><p>{t("measuredNote", { station: place(d.station.replace("IMD ", "")), km: d.km })}</p></div></div>
      <div className="panel-body stack" style={{ gap: 8 }}>
        <div className="measured" role="img" aria-label={t("measuredTotal", { mm: d.total_mm, wet: days.filter(([, v]) => v >= 2.5).length })}>
          {days.map(([date, v]) => (
            <div key={date} className="mbar" title={`${new Date(date + "T00:00:00").toLocaleDateString(locale, { day: "numeric", month: "short" })}: ${v} mm`}>
              <i style={{ height: `${Math.max(v > 0 ? 3 : 0, (v / max) * 100)}%` }} />
            </div>
          ))}
        </div>
        <p><strong>{t("measuredTotal", { mm: d.total_mm, wet: days.filter(([, v]) => v >= 2.5).length })}</strong></p>
      </div>
    </div>
  );
}
