/** Day-by-day boards for the week page and home: field-work calls and hazard chances.
 * Data: forecast days from /api/forecast (work = backend work_windows; hazards = verified probabilities). */
import { useLanguage } from "../LanguageContext";
import { pct, riskClass } from "./WeekStrip";
import { HAZARDS } from "../utils/forecastText";

const WORK = ["spray", "fertiliser", "drying"];
const WORK_CLASS = { good: "risk-low", check: "risk-mod", avoid: "risk-high" };

function DayHead({ days }) {
  const { locale, t } = useLanguage();
  const fmt = (iso, o) => new Date(iso + "T00:00:00").toLocaleDateString(locale, o);
  return (
    <thead><tr><th scope="col"><span className="sr-only">{t("activity")}</span></th>
      {days.map((d) => <th scope="col" key={d.date}><strong>{fmt(d.date, { weekday: "short" })}</strong><span>{fmt(d.date, { day: "numeric", month: "short" })}</span></th>)}
    </tr></thead>
  );
}

/** Good / check / avoid for spraying, fertiliser and harvest-drying on each day; with showRisk, the chance that rain
 * spoils the job (backend decisions.py). */
export function WorkBoard({ days, jobs = WORK, showRisk = false }) {
  const { t } = useLanguage();
  if (!days.some((d) => d.work)) return null;
  return (
    <div className="scroll-x">
      <table className="board">
        <DayHead days={days} />
        <tbody>
          {jobs.map((w) => (
            <tr key={w}>
              <th scope="row">{t(`work_${w}`)}</th>
              {days.map((d) => {
                const v = d.work?.[w];
                const why = d.work?.why?.[w];
                return <td key={d.date} className={v ? WORK_CLASS[v] : "risk-none"} title={why ? t(`why_${why}`) : undefined}>
                  {v ? t(v) : "–"}{showRisk && d.work?.risk?.[w] != null && <small className="why">{Math.max(1, Math.round(d.work.risk[w] * 100))}%</small>}
                  {why && <small className="why">{t(`whyShort_${why}`)}</small>}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Every hazard's chance on every day, shaded like the strip (low / moderate / high). */
export function HazardGrid({ days, focus }) {
  const { t } = useLanguage();
  return (
    <div className="scroll-x">
      <table className="board">
        <DayHead days={days} />
        <tbody>
          {HAZARDS.map((h) => (
            <tr key={h} className={focus === h ? "is-focus" : undefined}>
              <th scope="row">{t(h)}</th>
              {days.map((d) => <td key={d.date} className={riskClass(d.hazards[h])}>{pct(d.hazards[h])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
