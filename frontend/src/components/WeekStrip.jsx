/** Six-day strip: rain hangs from the top line, temperatures in the middle, the stage-relevant risk at the base. */
import { useLanguage } from "../LanguageContext";

// the hazard that matters at each rice stage (same mapping as the research evaluation and backend advice)
export const STAGE_HAZARD = { Germination: "rain_35", Vegetative: "heat_36", Panicle: "dry_day", Flowering: "heat_35", GrainFilling: "dry_day", Maturity: "rain_35" };
export const riskClass = (p) => (p == null ? "risk-none" : p >= 0.6 ? "risk-high" : p >= 0.3 ? "risk-mod" : "risk-low");
// quantile-derived chances stop at the 5-95% range and return exactly 2.5% / 97.5% beyond it;
// direct hazard models (backend events.pickle) give real small probabilities, shown as they are
export const atLimit = (p) => p != null && (Math.abs(p - 0.025) < 1e-6 || Math.abs(p - 0.975) < 1e-6);
export const pct = (p) => (p == null ? "–" : atLimit(p) ? (p < 0.5 ? "<5%" : ">95%") : p < 0.005 ? "<1%" : p > 0.995 ? ">99%" : `${Math.round(p * 100)}%`);

export default function WeekStrip({ days, compact = false, crop = "rice" }) {
  const { t, locale } = useLanguage();
  const maxRain = Math.max(10, ...days.map((d) => d.quantiles.precip?.p95 ?? 0));
  const h = (mm) => `${Math.min(100, (mm / maxRain) * 100)}%`;
  const fmt = (iso, o) => new Date(iso + "T00:00:00").toLocaleDateString(locale, o);
  return (
    <div className="week" role="table" aria-label="Six-day forecast">
      {days.map((d) => {
        const q = d.quantiles;
        const hz = d.focus_hazard ?? STAGE_HAZARD[d.rice_stage];
        const p = hz ? d.hazards[hz] : null;
        const label = crop !== "rice" ? t(`crop_${crop}`) : d.rice_stage ? t(d.rice_stage) : t("noStage");
        return (
          <div className="day" role="row" key={d.date}>
            <div className="day-name" role="cell"><strong>{fmt(d.date, { weekday: "short" })}</strong>{fmt(d.date, { day: "numeric", month: "short" })}</div>
            <div className="rain" role="cell" aria-label={q.precip ? `Rain about ${q.precip.p50.toFixed(1)} mm, up to ${q.precip.p95.toFixed(0)} mm` : "Rain unavailable"}>
              {q.precip && (
                <>
                  <div className="rain-range" style={{ height: h(q.precip.p95) }} />
                  <div className="rain-bar" style={{ height: h(q.precip.p50) }} />
                  <div className="rain-label" style={{ top: `calc(${h(q.precip.p50)} + 4px)` }}>{q.precip.p50 < 0.5 ? "0 mm" : `${q.precip.p50.toFixed(0)} mm`}</div>
                </>
              )}
            </div>
            <div className="temps" role="cell">
              <span className="hi">{q.tmax ? `${Math.round(q.tmax.p50)}°` : "–"}</span>
              <span className="lo">{q.tmin ? `${Math.round(q.tmin.p50)}°` : ""}</span>
            </div>
            <div className={`ground ${riskClass(p)}`} role="cell">
              <strong>{label}</strong>
              {hz && !compact && t("chanceOf", { p: pct(p), what: t(`s_${hz}`) })}
              {hz && compact && `${t(`s_${hz}`)} ${pct(p)}`}
            </div>
          </div>
        );
      })}
    </div>
  );
}
