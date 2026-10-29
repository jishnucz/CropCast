/** This week: current conditions, the six-day strip, what to do, hazard chances and the forecast ranges.
 * Data: shared forecast from /api/forecast (post-processed GFS, ECMWF, ICON) and /api/weather/current. */
import { useEffect, useState } from "react";
import { Download, Share2, Printer, AlertTriangle, Info } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import WeekStrip, { pct, atLimit } from "./WeekStrip";
import { FanChart, RainBars } from "./charts";
import { getJSON } from "../api";

const HAZARDS = ["heavy_rain_64", "rain_35", "heat_35", "heat_36", "dry_day"];
const METHOD = { mos: "linear MOS", lgbm: "LightGBM quantile regression", qrnn: "a quantile neural network", transformer: "a Transformer" };
const VAR = { tmax: "daytime high", tmin: "night low", precip: "rainfall" };
const barClass = (p) => (p >= 0.6 ? "bar high" : p >= 0.3 ? "bar mod" : "bar");

function toCSV(data) {
  const head = ["date", "rice_stage", "tmax_p50", "tmax_p05", "tmax_p95", "tmin_p50", "rain_p50_mm", "rain_p95_mm", ...HAZARDS.map((h) => `p_${h}`)];
  const f = (x) => (x == null ? "" : typeof x === "number" ? x.toFixed(2) : x);
  const rows = data.days.map((d) => [d.date, d.rice_stage, d.quantiles.tmax?.p50, d.quantiles.tmax?.p05, d.quantiles.tmax?.p95, d.quantiles.tmin?.p50,
    d.quantiles.precip?.p50, d.quantiles.precip?.p95, ...HAZARDS.map((h) => d.hazards[h])].map(f).join(","));
  return [head.join(","), ...rows].join("\n");
}

export default function PredictiveAdvisory({ field, forecast }) {
  const { t, locale } = useLanguage();
  const { data, error, loading, savedAt } = forecast;
  const [now, setNow] = useState(null);
  const nowLoc = data?.point?.nearest_verified_location || data?.location || field.location;

  useEffect(() => {
    setNow(null);
    getJSON(`/api/weather/current/${encodeURIComponent(nowLoc)}`).then((d) => setNow(d?.success ? d : null)).catch(() => {});
  }, [nowLoc]);

  const fmt = (iso, o) => new Date(iso + "T00:00:00").toLocaleDateString(locale, o);
  const place = field.coords ? t("yourField") : field.location;
  const peak = (k) => (data?.days || []).reduce((b, d) => (d.hazards[k] != null && d.hazards[k] > (b.p ?? -1) ? { p: d.hazards[k], date: d.date } : b), {});
  const advice = (data?.days || []).flatMap((d) => d.advice.map((a) => ({ date: d.date, a })));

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

      {now && (
        <section className="section" aria-label={t("rightNow")}>
          <div className="now">
            <div className="now-item"><span>{t("rightNow")}, {now.location}</span><strong>{now.temperature.toFixed(1)}°C</strong></div>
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
            <WeekStrip days={data.days} />
            <div className="legend-row">
              <span><i className="swatch" style={{ background: "var(--rain)" }} />Most likely rain</span>
              <span><i className="swatch risk-low" />{t("low")} &lt; 30%</span>
              <span><i className="swatch risk-mod" />{t("moderate")} 30–60%</span>
              <span><i className="swatch risk-high" />{t("high")} ≥ 60%</span>
            </div>
            {!field.sowing && <div className="msg"><Info size={16} />Stages use the usual {field.season} sowing date. Enter your sowing date above for your own crop stages.</div>}
          </section>

          <section className="section">
            <div className="section-head"><h2>{t("whatToDo")}</h2></div>
            {advice.length ? (
              <div className="advice">{advice.map(({ date, a }) => <div className="advice-item" key={date + a}><time dateTime={date}>{fmt(date, { weekday: "short", day: "numeric", month: "short" })}</time><span>{a}</span></div>)}</div>
            ) : <div className="msg msg-plain">{t("nothingUrgent")}</div>}
          </section>

          <section className="section">
            <div className="section-head"><h2>{t("hazardChances")}</h2><p>{t("hazardNote")}</p></div>
            <div className="panel"><div className="panel-body">
              {HAZARDS.map((k) => {
                const { p, date } = peak(k);
                return (
                  <div className="hz" key={k}>
                    <span>{t(k)}</span>
                    <div className={barClass(p)} role="img" aria-label={pct(p)}><i style={{ width: `${Math.round((p ?? 0) * 100)}%` }} /></div>
                    <span className="hz-when"><span className="bar-pct">{pct(p)}</span> {date && !atLimit(p) && p >= 0.01 && fmt(date, { weekday: "short", day: "numeric" })}</span>
                  </div>
                );
              })}
            </div></div>
          </section>

          <section className="section">
            <div className="grid-2">
              <div className="panel"><div className="panel-head"><div><h3>{t("rainOutlook")}</h3><p>{t("rainNote")}</p></div></div><div className="panel-body"><RainBars days={data.days} /></div></div>
              <div className="panel"><div className="panel-head"><div><h3>{t("tempRange")}</h3><p>{t("tempNote")}</p></div></div><div className="panel-body">
                <FanChart days={data.days} variable="tmax" color="#b8461b" />
                <FanChart days={data.days} variable="tmin" color="#1f5fa8" height={150} />
              </div></div>
            </div>
          </section>

          {data.methods && (
            <p className="muted">
              Corrected with {Object.entries(data.methods).map(([v, m]) => `${METHOD[m] || m} for ${VAR[v]}`).join(", ")}, the methods that scored best in testing.
              Models trained on data up to {fmt(data.models_trained_through, { day: "numeric", month: "short", year: "numeric" })}.
            </p>
          )}
        </>
      )}
    </>
  );
}
