/** Accuracy in plain words for farmers: typical errors at real IMD weather stations, what a rain chance means in
 * practice, the comparison with IMD's own district forecast, and the live check. Every number is read from the
 * results files (/api/research/results, /paper-tables, /live); nothing is typed in by hand. */
import { useEffect, useState } from "react";
import { getJSON } from "../api";
import { useLanguage } from "../LanguageContext";

const UNIT = { tmax: "°C", tmin: "°C", precip: "mm" };

function Bars({ rows, unit }) {
  const max = Math.max(...rows.map((r) => r.v || 0), 0.01);
  return (
    <div className="stack" style={{ gap: 4 }}>
      {rows.map((r) => (
        <div className="hz" key={r.label} style={{ gridTemplateColumns: "minmax(150px,1.2fr) 2fr 70px" }}>
          <span>{r.label}</span>
          <div className={`bar ${r.ours ? "high" : ""}`}><i style={{ width: `${Math.round(((r.v || 0) / max) * 100)}%` }} /></div>
          <span className="bar-pct">{r.v == null ? "–" : `${r.v.toFixed(1)} ${unit}`}</span>
        </div>
      ))}
    </div>
  );
}

/** Of past days given about this chance of rain, how many had rain (dry-day reliability of the served forecast). */
function rainMeaning(rel) {
  const bins = (rel || []).map((b) => ({ wet_p: 1 - b.p_mean, wet_o: 1 - b.o_freq, n: b.n })).filter((b) => b.n >= 50);
  const near = bins.sort((a, b) => Math.abs(a.wet_p - 0.7) - Math.abs(b.wet_p - 0.7))[0];
  return near ? { said: Math.round(near.wet_p * 100), fell: Math.round(near.wet_o * 10), n: near.n } : null;
}

export default function PlainAccuracy({ res }) {
  const { t } = useLanguage();
  const [tables, setTables] = useState(null);
  const [live, setLive] = useState(null);
  const [served, setServed] = useState(null);
  useEffect(() => {
    getJSON("/api/research/paper-tables").then(setTables).catch(() => setTables(null));
    getJSON("/api/research/live").then(setLive).catch(() => setLive(null));
    getJSON("/api/research/served").then(setServed).catch(() => setServed(null));
  }, []);
  const st = res?.vs_station;
  const V = served?.variables;
  if (!V || !st?.scores) return null;
  // the forecast as served: station-calibrated where that verified better (leave-one-station-out scores)
  const key = (v) => (String(served.calibration?.[v] || "").startsWith("PIT") ? "cv_calibrated_loso" : "cv_raw");
  const rawBest = (s) => ["raw_ecmwf", "raw_gfs", "raw_icon", "raw_mean"].filter((k) => s[k]).sort((a, b) => s[a].mae - s[b].mae)[0];
  const meaning = rainMeaning(V.precip?.[key("precip")]?.events?.dry_day?.reliability);
  const heat = V.tmax?.[key("tmax")]?.events?.heat_35;
  const cover = V.tmax?.[key("tmax")]?.coverage80;
  const official = tables?.official_comparison?.truth?.station;
  const liveSt = live?.vs_station?.by_var;

  return (
    <section className="section">
      <div className="section-head"><h2>{t("acc_plainTitle")}</h2>
        <p>{t("acc_plainNote2", { from: V.tmax.period?.[0], to: V.tmax.period?.[1] })}</p></div>
      <div className="grid-2">
        {["tmax", "tmin"].map((v) => {
          const o = V[v]?.[key(v)], s = st.scores[v], r = s?.[rawBest(s || {})];
          if (!o) return null;
          return (
            <div className="panel" key={v}><div className="panel-body stack">
              <p><strong>{t(`acc_${v}`)}:</strong> {t("acc_within", { x: o.mae.toFixed(1), unit: UNIT[v] })}</p>
              <Bars unit={UNIT[v]} rows={[{ label: t("acc_ours"), v: o.mae, ours: true }, ...(r ? [{ label: t("acc_raw"), v: r.mae }] : []),
                { label: t("acc_usualStation"), v: o.mae_station_clim }]} />
            </div></div>
          );
        })}
      </div>
      <div className="stack" style={{ marginTop: 12 }}>
        {cover != null && <p>{t("acc_range", { x: Math.round(cover * 10) })}</p>}
        {meaning && <p>{t(Math.abs(meaning.said - meaning.fell * 10) <= 10 ? "acc_rainMeaning" : meaning.said > meaning.fell * 10 ? "acc_rainTooHigh" : "acc_rainTooLow",
          { said: meaning.said, fell: meaning.fell })}</p>}
        {heat && heat.bss_vs_station_clim < 0 && <p>{t("acc_heatWeak")}</p>}
        {V.precip?.decisions && <ul className="plain-list">{Object.entries(V.precip.decisions).map(([job, d]) => d.go_ok != null && (
          <li key={job}>{t("acc_jobRecord", { job: t(`work_${job}`), x: Math.round(d.go_ok * 10), y: d.wait_spoiled == null ? "–" : Math.round(d.wait_spoiled * 10) })}</li>))}</ul>}
        <p>{t("acc_rainHard")}</p>
        {official?.tmax && (
          <p>{t("acc_official", { ours: official.tmax.mae.ours_median.toFixed(1), imd: official.tmax.mae.imd_official.toFixed(1),
            oursR: official.precip ? official.precip.mae.ours_median.toFixed(1) : "–", imdR: official.precip ? official.precip.mae.imd_official.toFixed(1) : "–" })}</p>
        )}
        {/* the live record is shown only from 30 issue days: fewer days give an error too uncertain to mean much (audit N 5) */}
        {live?.first_issue && (liveSt?.tmax && live.vs_station.n_issue_days >= 30
          ? <p>{t("acc_live", { date: live.first_issue, n: live.vs_station.n_issue_days, x: liveSt.tmax.mae_postprocessed.toFixed(1) })}</p>
          : <p>{t("acc_liveSoon", { date: live.first_issue })}</p>)}
        <p className="muted">{t("acc_plainLimits")}</p>
      </div>
    </section>
  );
}
