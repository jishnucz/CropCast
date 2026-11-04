/** Crop damaged? A dated loss record with weather evidence and the insurance steps (PMFBY: tell the insurer within
 * 72 hours). Data: POST /api/farmer/loss-report. */
import { useState } from "react";
import { Phone, Share2 } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { useToast } from "./Toast";
import { API } from "../config";

const CAUSES = ["heavy_rain", "flood", "drought", "wind", "pest", "disease", "other"];

export default function LossReport({ field, location }) {
  const { t, locale } = useLanguage();
  const toast = useToast();
  const [today] = useState(() => new Date().toISOString().slice(0, 10));
  const [f, setF] = useState({ cause: "", date: today, area: "", share: "" });
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await fetch(`${API}/api/farmer/loss-report`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ location, crop: field.crop, cause: f.cause, date_noticed: f.date,
          area_ha: f.area ? Number(f.area) : null, share_lost_pct: f.share ? Number(f.share) : null }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : `server returned ${r.status}`);
      setRes(d);
    } catch (err) {
      toast.error(t("reportFailed", { why: err.message }));
    } finally {
      setBusy(false);
    }
  };

  const fmt = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "short", day: "numeric", month: "short" });
  const summary = res && [
    `${t("lossTitle")}: ${t(`crop_${field.crop}`)}, ${location}`,
    `${t("lossCause")}: ${t(`cause_${f.cause}`)}; ${t("lossDate")}: ${fmt(f.date)}${f.area ? `; ${f.area} ha` : ""}${f.share ? `; ${f.share}%` : ""}`,
    `${t("lossId")}: ${res.report_id}`,
    ...res.weather_evidence.map((e) => `${fmt(e.date)}: ${t("rain")} ${e.rain_mm ?? "–"} mm, ${t("wind")} ${e.wind_max_kmh ?? "–"} km/h`),
    `(${res.evidence_note})`,
  ].join("\n");

  return (
    <div className="panel">
      <div className="panel-head"><div><h3>{t("lossTitle")}</h3><p>{t("lossNote")}</p></div></div>
      <div className="panel-body stack" style={{ gap: 12 }}>
        {!res ? (
          <form className="stack" style={{ gap: 12 }} onSubmit={submit}>
            <div className="suggestions" role="group" aria-label={t("lossCause")}>
              {CAUSES.map((c) => <button type="button" key={c} className="chip" aria-pressed={f.cause === c} onClick={() => setF({ ...f, cause: c })}>{t(`cause_${c}`)}</button>)}
            </div>
            <div className="grid-3">
              <label className="field">{t("lossDate")}<input className="control" type="date" value={f.date} max={today} onChange={set("date")} required /></label>
              <label className="field">{t("lossArea")}<input className="control" type="number" min="0.01" step="0.01" value={f.area} onChange={set("area")} /></label>
              <label className="field">{t("lossShare")}<input className="control" type="number" min="0" max="100" step="5" value={f.share} onChange={set("share")} /></label>
            </div>
            <div><button className="btn btn-primary" disabled={!f.cause || busy}>{t("lossSave")}</button></div>
          </form>
        ) : (
          <>
            <div className={`today ${res.hours_left_to_intimate > 0 ? "today-warn" : "today-plain"}`}>
              <p>{res.hours_left_to_intimate > 0 ? t("lossHoursLeft", { h: res.hours_left_to_intimate }) : t("lossLate")}</p>
              <span>{t("lossId")}: {res.report_id}</span>
            </div>
            {res.weather_evidence.length > 0 && (
              <div className="scroll-x"><table className="table">
                <thead><tr><th>{t("lossDate")}</th><th className="r">{t("rain")} (mm)</th><th className="r">{t("lossTmax")}</th><th className="r">{t("wind")} (km/h)</th></tr></thead>
                <tbody>{res.weather_evidence.map((e) => <tr key={e.date}><td>{fmt(e.date)}</td><td className="r">{e.rain_mm ?? "–"}</td><td className="r">{e.tmax ?? "–"}</td><td className="r">{e.wind_max_kmh ?? "–"}</td></tr>)}</tbody>
              </table></div>
            )}
            <p className="muted">{res.evidence_note}</p>
            <ul className="stack" style={{ gap: 4 }}>{res.insurance_steps.map((s) => <li key={s}>{s}</li>)}</ul>
            <div className="btn-row">
              <a className="btn btn-primary" href="tel:14447"><Phone size={16} />{t("lossCall")}</a>
              <a className="btn" href={`https://wa.me/?text=${encodeURIComponent(summary)}`} target="_blank" rel="noopener noreferrer"><Share2 size={16} />{t("share")}</a>
              <button className="btn btn-quiet" onClick={() => { setRes(null); setF({ cause: "", date: today, area: "", share: "" }); }}>{t("lossNew")}</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
