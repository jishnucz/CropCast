/** This week: what to do, current conditions, the six-day strip, field-work windows, hazard chances by day and the
 * forecast ranges. Data: shared forecast from /api/forecast (post-processed GFS, ECMWF, ICON) and /api/weather/current. */
import { useEffect, useState } from "react";
import { Download, Share2, Printer, AlertTriangle, Info } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import WeekStrip, { pct } from "./WeekStrip";
import { FanChart, RainBars } from "./charts";
import { WorkBoard, HazardGrid } from "./WeekBoards";
import { HAZARDS, todayMessage, adviceOf, alertText } from "../utils/forecastText";
import { DiseaseRisk } from "./TodayPanels";
import { NextHours } from "./TodayPanels";
import { getJSON } from "../api";

const METHOD = { mos: "linear MOS", lgbm: "LightGBM quantile regression", qrnn: "a quantile neural network", transformer: "a Transformer" };
const VAR = { tmax: "daytime high", tmin: "night low", precip: "rainfall" };

function toCSV(data) {
  const head = ["date", "rice_stage", "tmax_p50", "tmax_p05", "tmax_p95", "tmin_p50", "rain_p50_mm", "rain_p95_mm", ...HAZARDS.map((h) => `p_${h}`)];
  const f = (x) => (x == null ? "" : typeof x === "number" ? x.toFixed(2) : x);
  const rows = data.days.map((d) => [d.date, d.rice_stage, d.quantiles.tmax?.p50, d.quantiles.tmax?.p05, d.quantiles.tmax?.p95, d.quantiles.tmin?.p50,
    d.quantiles.precip?.p50, d.quantiles.precip?.p95, ...HAZARDS.map((h) => d.hazards[h])].map(f).join(","));
  return [head.join(","), ...rows].join("\n");
}

export default function PredictiveAdvisory({ field, forecast }) {
  const { t, locale, language, place: placeOf } = useLanguage();
  const { data, error, loading, savedAt } = forecast;
  const [now, setNow] = useState(null);
  const [hourly, setHourly] = useState(null);
  const nowLoc = data?.point?.nearest_verified_location || data?.location || field.location;

  useEffect(() => {
    setNow(null);
    getJSON(`/api/weather/current/${encodeURIComponent(nowLoc)}`).then((d) => setNow(d?.success ? d : null)).catch(() => {});
  }, [nowLoc]);
  useEffect(() => {
    const q = field.coords ? `lat=${field.coords.lat}&lon=${field.coords.lon}` : `location=${encodeURIComponent(field.location)}`;
    getJSON(`/api/weather/hourly?${q}`, { ttl: 900000 }).then(setHourly).catch(() => setHourly(null));
  }, [field.location, field.coords]);

  const fmt = (iso, o) => new Date(iso + "T00:00:00").toLocaleDateString(locale, o);
  const place = field.coords ? t("yourField") : placeOf(field.location);
  const advice = (data?.days || []).flatMap((d) => adviceOf(d, language).map((a) => ({ date: d.date, a })));

  const download = () => {
    const blob = new Blob([toCSV(data)], { type: "text/csv" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `cropcast_${data.location}_${data.issued}.csv` });
    a.click(); URL.revokeObjectURL(a.href);
  };
  const share = () => {
    const lines = data.days.map((d) => `${fmt(d.date, { weekday: "short", day: "numeric" })}: ${Math.round(d.quantiles.tmax?.p50 ?? NaN)}°C, rain ${(d.quantiles.precip?.p50 ?? 0).toFixed(0)} mm, heavy rain ${pct(d.hazards.rain_35)}`);
    const text = [`CropCast ${place}, issued ${data.issued}`, ...lines, ...advice.map(({ a }) => a)].join("\n");
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener");
  };

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("nextSix", { place })}</h1>
          {data && <p>{t("issued", { date: fmt(data.issued, { day: "numeric", month: "long" }) })}{data.point && ` ${t("nearest", { loc: data.point.nearest_verified_location, km: data.point.distance_km })}`}</p>}
        </div>
        {data && (
          <div className="btn-row">
            <button className="btn" onClick={download}><Download size={16} />{t("download")}</button>
            <button className="btn" onClick={share}><Share2 size={16} />{t("share")}</button>
            <button className="btn btn-icon" onClick={() => window.print()} aria-label={t("print")}><Printer size={16} /></button>
          </div>
        )}
      </div>

      {loading && !data && <div className="msg msg-plain">{t("loading")}</div>}
      {error && savedAt && <div className="msg msg-warn"><AlertTriangle size={16} />{t("savedCopy", { when: new Date(savedAt).toLocaleString(locale) })}</div>}
      {error && !data && <div className="msg msg-error"><AlertTriangle size={16} />The forecast could not be loaded: {error}. Check the connection and that the server is running.</div>}

      {data && (() => {
        const today = todayMessage(data, t, locale, language);
        return (
          <section className="section">
            <div className="section-head"><h2>{t("whatToDo")}</h2></div>
            <div className={`today today-${today.tone}`}><p>{today.text}</p></div>
            {data.alerts?.map((a) => <div className="msg msg-warn" key={a.kind}><AlertTriangle size={16} /><span><strong>{t({ strong_wind: "windAlert", heavy_rain: "rainAlert" }[a.kind] || "dryWeek")}.</strong> {alertText(a, language)}</span></div>)}
            {advice.some(({ a }) => a !== today.text) && (
              <div className="advice">{advice.filter(({ a }) => a !== today.text).map(({ date, a }) => <div className="advice-item" key={date + a}><time dateTime={date}>{fmt(date, { weekday: "short", day: "numeric", month: "short" })}</time><span>{a}</span></div>)}</div>
            )}
          </section>
        );
      })()}

      {hourly && <section className="section"><NextHours hourly={hourly} /></section>}

      {data?.disease_risk?.length > 0 && <section className="section"><DiseaseRisk risks={data.disease_risk} crop={data.crop} /></section>}

      {now && (
        <section className="section" aria-label={t("rightNow")}>
          <div className="now">
            <div className="now-item"><span>{t("rightNow")}, {placeOf(now.location)}</span><strong>{now.temperature.toFixed(1)}°C</strong></div>
            <div className="now-item"><span>{t("humidity")}</span><strong>{now.humidity}%</strong></div>
            <div className="now-item"><span>{t("rainNow")}</span><strong>{now.rainfall.toFixed(1)} <small>mm</small></strong></div>
            {now.soil_moisture != null && <div className="now-item"><span>{t("soil")}</span><strong>{(now.soil_moisture * 100).toFixed(0)}% <small>vol.</small></strong></div>}
            <div className="now-item"><span>{t("wind")}</span><strong>{now.wind.toFixed(0)} <small>km/h</small></strong></div>
          </div>
        </section>
      )}

      {data && (
        <>
          <section className="section">
            <WeekStrip days={data.days} crop={data.crop} />
            <div className="legend-row">
              <span><i className="swatch" style={{ background: "var(--rain)" }} />Most likely rain</span>
              <span><i className="swatch risk-low" />{t("low")} &lt; 30%</span>
              <span><i className="swatch risk-mod" />{t("moderate")} 30–60%</span>
              <span><i className="swatch risk-high" />{t("high")} ≥ 60%</span>
            </div>
            {!field.sowing && data.crop === "rice" && <div className="msg"><Info size={16} />Stages use the usual {field.season} sowing date. Enter your sowing date above for your own crop stages.</div>}
          </section>

          <section className="section">
            <div className="section-head"><h2>{t("fieldWork")}</h2><p>{t("fieldWorkNote")}</p></div>
            <WorkBoard days={data.days} />
          </section>

          <section className="section">
            <div className="section-head"><h2>{t("hazardByDay")}</h2><p>{t("hazardNote")}</p></div>
            <HazardGrid days={data.days} focus={data.days[0]?.focus_hazard} />
          </section>

          <section className="section">
            <div className="grid-2">
              <div className="panel"><div className="panel-head"><div><h3>{t("rainOutlook")}</h3><p>{t("rainNote")}{data.rain_window === "0830" ? ` ${t("rainWindow")}` : ""}</p></div></div><div className="panel-body"><RainBars days={data.days} /></div></div>
              <div className="panel"><div className="panel-head"><div><h3>{t("tempRange")}</h3><p>{t("tempNote")}</p></div></div><div className="panel-body">
                <FanChart days={data.days} variable="tmax" color="#b8461b" />
                <FanChart days={data.days} variable="tmin" color="#1f5fa8" height={150} />
                <p className="muted">{t("normalLine")}</p>
              </div></div>
            </div>
          </section>

          {data.methods && (
            <p className="muted">
              Corrected with {Object.entries(data.methods).map(([v, m]) => `${METHOD[m] || m} for ${VAR[v]}`).join(", ")}, the methods that scored best in testing.
              Models trained on data up to {fmt(data.models_trained_through, { day: "numeric", month: "short", year: "numeric" })}.
              {data.rain_trained_on && data.rain_trained_on !== "ERA5" && ` Rain is learned from rain-gauge data (${data.rain_trained_on.replace("IMD 0.25 deg gauge-gridded rain", "IMD")}).`}
            </p>
          )}
        </>
      )}
    </>
  );
}
