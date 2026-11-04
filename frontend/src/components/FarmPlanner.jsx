/** Farm planner in plain words: this week's jobs, crop stages, water, pests, fertiliser in bags, a farm diary, schemes.
 * Data: forecast (work windows, disease risk), /api/calendar, /api/water (FAO-56 Kc x ET0 against forecast rain). */
import { useEffect, useMemo, useState } from "react";
import { Info, AlertTriangle, ExternalLink, Trash2 } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";
import { CropWatch, DiseaseRisk } from "./TodayPanels";
import { FieldDetails, SOIL_PERC, UNIT_HA } from "./FieldMap";

const SOW_DOY = { Virippu: 121, Mundakan: 258, Puncha: 349 }; // as backend/nwp_advisory.SOW_DOY
const DAY = 86400000;
const WORK = ["spray", "fertiliser", "drying"];

function sowingDate(field) {
  if (field.sowing) return new Date(field.sowing + "T00:00:00");
  const now = new Date(), y = now.getFullYear();
  const d = new Date(y, 0, SOW_DOY[field.season]);
  return d > now ? new Date(y - 1, 0, SOW_DOY[field.season]) : d;
}

function useJSON(url) {
  const [s, setS] = useState({ data: null, error: null });
  useEffect(() => {
    if (!url) return;
    let live = true;
    setS({ data: null, error: null });
    getJSON(url)
      .then((data) => live && setS({ data, error: null })).catch((e) => live && setS({ data: null, error: e.message }));
    return () => { live = false; };
  }, [url]);
  return s;
}

const fieldSoil = (field) => field.site?.soil?.texture || "clay loam";

export function waterURL(field, soil) {
  const crop = field.crop || "rice";
  const q = new URLSearchParams({ season: field.season, crop, ...(field.sowing ? { sowing_date: field.sowing } : {}),
    ...(crop === "rice" ? { perc_mm: SOIL_PERC[soil || fieldSoil(field)] ?? 3 } : {}),
    ...(crop === "rice" && field.variety ? { variety_days: field.variety } : {}),
    ...(crop === "rice" && field.stage ? { stage: field.stage } : {}),
    ...(field.coords ? { lat: field.coords.lat, lon: field.coords.lon } : { location: field.location }) });
  return `/api/water?${q}`;
}

// the backend adds seepage under standing water (perc_mm) for rice; rain is the expected (mean) amount
export const waterNeed = (data) => ({ short: data.days.reduce((a, d) => a + (d.deficit ?? 0), 0),
  rain: data.days.reduce((a, d) => a + (d.rain_expected ?? d.rain_p50 ?? 0), 0), use: data.days.reduce((a, d) => a + (d.etc ?? 0), 0) });

/* ── This week ────────────────────────────────────────────────────────── */
function Week({ field, forecast, locale }) {
  const { t, language } = useLanguage();
  const crop = field.crop || "rice";
  const days = forecast?.data?.days || [];
  const stage = days[0]?.rice_stage;
  const water = useJSON(waterURL(field));
  const wd = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "long", day: "numeric" });
  const need = water.data && waterNeed(water.data);
  return (
    <div className="stack">
      {crop === "rice" && stage && (
        <div className="msg"><Info size={16} /><span><strong>{t("pl_stageNow", { stage: t(stage) })}</strong> {t(`job_${stage}`)}</span></div>
      )}
      <h3>{t("pl_goodDays")}</h3>
      {days.some((d) => d.work) ? (
        <ul className="plain-list">{WORK.map((w) => {
          const good = days.filter((d) => d.work?.[w] === "good").map((d) => wd(d.date));
          return <li key={w}><strong>{t(`work_${w}`)}:</strong> {good.length ? good.join(", ") : t("pl_noGoodDay")}</li>;
        })}</ul>
      ) : <p className="muted">{t("loading")}</p>}
      <h3>{t("pl_waterQ")}</h3>
      {water.error && <p className="muted">{water.error}</p>}
      {need && <p>{need.short < 5 ? t("pl_waterNo", { rain: need.rain.toFixed(0) }) : t("pl_waterYes", { cm: (need.short / 10).toFixed(1), rain: need.rain.toFixed(0) })}</p>}
      {water.data?.recent_rain && <p className="muted">{t("pl_measured", { station: water.data.recent_rain.station, n: Object.keys(water.data.recent_rain.days).length, mm: water.data.recent_rain.total_mm })}</p>}
      <DiseaseRisk risks={forecast?.data?.disease_risk} crop={crop} />
      {!forecast?.data?.disease_risk?.length && <p className="muted">{t("pl_noRisk")}</p>}
      {language !== "en" && <p className="muted">{t("pl_reviewNote")}</p>}
    </div>
  );
}

/* ── Crop stages (rice) ───────────────────────────────────────────────── */
function Calendar({ field, locale }) {
  const { t } = useLanguage();
  const { data, error } = useJSON(`/api/calendar?season=${field.season}`);
  if (error) return <div className="msg msg-error">{error}</div>;
  if (!data) return <p className="muted">{t("loading")}</p>;
  const sow = sowingDate(field);
  const today = Math.floor((Date.now() - sow) / DAY) + 1;
  const last = data.stages[data.stages.length - 1].end_day;
  const fmt = (n) => new Date(sow.getTime() + (n - 1) * DAY).toLocaleDateString(locale, { day: "numeric", month: "short" });
  return (
    <div className="stack">
      <div className="stack" style={{ gap: 6 }}>
        <div className="section-head">
          <span>{today < 1 ? t("pl_notSown") : today > last ? t("pl_seasonDone") : t("dayOf", { n: today, total: last })}</span>
          <span className="muted">{t("pl_harvestAround", { date: fmt(last) })}{field.sowing ? "" : ` (${t("usualSowing").toLowerCase()})`}</span>
        </div>
        <div className="season-bar"><i style={{ width: `${Math.max(0, Math.min(100, (today / last) * 100))}%` }} /></div>
      </div>
      <div className="timeline">
        {data.stages.map((s) => {
          const state = today > s.end_day ? "done" : today >= s.start_day ? "now" : "";
          return (
            <div className={`tl-row ${state}`} key={s.stage}>
              <span className="tl-dot" />
              <div><strong>{t(s.stage)}</strong> <span className="muted">{fmt(s.start_day)} – {fmt(s.end_day)}</span><div>{t(`job_${s.stage}`)}</div></div>
              {s.sensitivity === "High" && <span className="tag tag-heat">{t("pl_careful")}</span>}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ── Water ────────────────────────────────────────────────────────────── */
function Water({ field, locale }) {
  const { t } = useLanguage();
  const rice = (field.crop || "rice") === "rice";
  const [soil, setSoil] = useState(fieldSoil(field));
  const { data, error } = useJSON(waterURL(field, soil));
  if (error) return <div className="msg msg-error"><AlertTriangle size={16} />{error}</div>;
  if (!data) return <p className="muted">{t("loading")}</p>;
  const need = waterNeed(data);
  const perc = rice ? data.perc_mm || 0 : 0;
  const f1 = (x) => (x == null ? "–" : x.toFixed(1));
  const wd = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "short", day: "numeric" });
  return (
    <div className="stack">
      <p style={{ fontSize: "1.1rem" }}><strong>{need.short < 5 ? t("pl_waterNo", { rain: need.rain.toFixed(0) }) : t("pl_waterYes", { cm: (need.short / 10).toFixed(1), rain: need.rain.toFixed(0) })}</strong></p>
      {data.recent_rain && <p className="muted">{t("pl_measured", { station: data.recent_rain.station, n: Object.keys(data.recent_rain.days).length, mm: data.recent_rain.total_mm })}</p>}
      {rice && (
        <label className="field" style={{ maxWidth: 280 }}>{t("pl_soil")}
          <select className="control" value={soil} onChange={(e) => setSoil(e.target.value)}>
            {Object.keys(SOIL_PERC).map((k) => <option key={k} value={k}>{t(`tex_${k.replace(/ /g, "_")}`)}</option>)}
          </select>
          <span className="muted">{field.site?.soil ? t("pl_soilFromMap") : t("pl_soilMark")}</span>
        </label>
      )}
      <ul className="plain-list">{data.days.map((d) => {
        const short = d.deficit ?? 0;
        return <li key={d.date}><strong>{wd(d.date)}:</strong> {short < 1 ? t("pl_dayEnough") : t("pl_dayShort", { mm: short.toFixed(0) })}</li>;
      })}</ul>
      <p className="muted">{t("pl_waterHow")}</p>
      <details>
        <summary className="muted">{t("pl_details")}</summary>
        <div className="scroll-x">
          <table className="table">
            <thead><tr><th>Day</th><th className="r">ET₀</th><th className="r">Kc</th><th className="r">Crop use</th><th className="r">Rain</th><th className="r">Short by</th></tr></thead>
            <tbody>{data.days.map((d) => (
              <tr key={d.date}><td>{wd(d.date)}</td><td className="r">{f1(d.et0)}</td><td className="r">{d.kc ?? "–"}</td><td className="r">{f1(d.etc)}</td><td className="r">{f1(d.rain_expected ?? d.rain_p50)}</td><td className="r">{f1(d.deficit)}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="muted">{t("pl_waterTable", { perc })}</p>
      </details>
    </div>
  );
}

/* ── Fertiliser in bags: sourced dose for the field's state and rice duration ─────────────── */
function Fertiliser({ profile, field, crop }) {
  const { t } = useLanguage();
  const q = new URLSearchParams({ crop, ...(field.variety ? { variety_days: field.variety } : {}),
    ...(field.coords ? { lat: field.coords.lat, lon: field.coords.lon } : { location: field.location }) });
  const { data, error } = useJSON(`/api/farmer/fertiliser?${q}`);
  const startHa = field.area_ha || (profile?.landSize ? +profile.landSize : null);
  const [v, setV] = useState({ area: startHa ? +(startHa / UNIT_HA.acre).toFixed(2) : 1, unit: "acre", n: null, p: null, k: null, urea: 266.5, dap: 1350, mop: 1700 });
  const dose = { n: v.n ?? data?.n ?? 0, p: v.p ?? data?.p2o5 ?? 0, k: v.k ?? data?.k2o ?? 0 };
  const set = (k) => (e) => setV({ ...v, [k]: e.target.value });
  const r = useMemo(() => {
    const ha = (+v.area || 0) * UNIT_HA[v.unit];
    const dap = (+dose.p / 0.46) * ha;                           // DAP 18-46-0 supplies all the P
    const urea = Math.max(0, (+dose.n * ha - dap * 0.18) / 0.46); // the rest of the N from urea (46% N)
    const mop = (+dose.k / 0.6) * ha;                            // MOP 60% K2O
    const cost = (urea / 45) * v.urea + (dap / 50) * v.dap + (mop / 50) * v.mop;
    return { urea, dap, mop, cost };
  }, [v, dose.n, dose.p, dose.k]);
  if (error) return <div className="msg msg-error">{error}</div>;
  if (!data) return <p className="muted">{t("loading")}</p>;
  if (crop !== "rice") {
    return (
      <div className="stack">
        {data.cards.length ? data.cards.map((c) => <div key={c.title}><h3>{c.title}</h3><p>{c.text}</p><p className="muted">{c.source}</p></div>)
          : <div className="msg"><Info size={16} />{t("pl_noDose")}</div>}
        {data.cards.length > 0 && <p className="muted">{t("pl_guideEnglish")}</p>}
      </div>
    );
  }
  const bags = (kg, size) => t("pl_bags", { n: (kg / size).toFixed(1), kg: kg.toFixed(0), size });
  const num = (k, label, value, step = 1) => <label className="field">{label}<input className="control" type="number" min="0" step={step} value={value} onChange={set(k)} /></label>;
  return (
    <div className="stack">
      <div className="msg"><Info size={16} /><span>{t("pl_doseFor", { n: dose.n, p: dose.p, k: dose.k, d: data.variety_days })} <span className="muted">{data.source}</span></span></div>
      <div className="grid-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: 10 }}>
        {num("area", t("pl_area"), v.area, 0.01)}
        <label className="field">{t("pl_unit")}
          <select className="control" value={v.unit} onChange={set("unit")}>{Object.keys(UNIT_HA).map((u) => <option key={u} value={u}>{t(`unit_${u}`)}</option>)}</select>
        </label>
      </div>
      {field.area_ha && <p className="muted">{t("pl_areaFromField")}</p>}
      <div className="kv" style={{ fontSize: "1.05rem" }}>
        <span>{t("pl_urea")}</span><span><strong>{bags(r.urea, 45)}</strong></span>
        <span>{t("pl_dap")}</span><span><strong>{bags(r.dap, 50)}</strong></span>
        <span>{t("pl_mop")}</span><span><strong>{bags(r.mop, 50)}</strong></span>
        <span className="total">{t("pl_cost")}</span><span className="total">₹{Math.round(r.cost).toLocaleString("en-IN")}</span>
      </div>
      <p>{t("pl_splits", { n: data.splits.length, when: data.splits.map((x) => t(`split_${x.replace(/ /g, "_")}`)).join(", ") })}</p>
      {field.site?.soil?.ph < 5.5 && <div className="msg msg-warn"><AlertTriangle size={16} />{t("fdn_acidic", { ph: field.site.soil.ph })}</div>}
      <details>
        <summary className="muted">{t("pl_changeDose")}</summary>
        <div className="grid-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: 10, marginTop: 8 }}>
          {num("n", "N (kg/ha)", dose.n)}{num("p", "P₂O₅ (kg/ha)", dose.p)}{num("k", "K₂O (kg/ha)", dose.k)}
          {num("urea", t("pl_priceUrea"), v.urea, 0.5)}{num("dap", t("pl_priceDap"), v.dap)}{num("mop", t("pl_priceMop"), v.mop)}
        </div>
      </details>
      <p className="muted">{t("pl_doseNote")}</p>
    </div>
  );
}

/* ── Farm diary (this phone only; cleared on sign-out) ────────────────── */
const DIARY = "cc_diary";
const KINDS = ["sowing", "fertiliser", "spray", "water", "weeding", "harvest", "sale", "other"];
const loadDiary = () => { try { return JSON.parse(localStorage.getItem(DIARY)) || []; } catch { return []; } };

function Diary({ locale }) {
  const { t } = useLanguage();
  const today = new Date().toISOString().slice(0, 10);
  const [rows, setRows] = useState(loadDiary);
  const [f, setF] = useState({ date: today, kind: "fertiliser", note: "", amount: "" });
  const save = (next) => { setRows(next); try { localStorage.setItem(DIARY, JSON.stringify(next)); } catch { /* storage full or blocked: kept for this visit */ } };
  const add = (e) => {
    e.preventDefault();
    if (!f.date) return;
    save([{ ...f, id: Date.now(), amount: f.amount === "" ? 0 : Math.max(0, +f.amount) }, ...rows].sort((a, b) => b.date.localeCompare(a.date)));
    setF({ ...f, note: "", amount: "" });
  };
  const spent = rows.filter((r) => r.kind !== "sale").reduce((a, r) => a + r.amount, 0);
  const earned = rows.filter((r) => r.kind === "sale").reduce((a, r) => a + r.amount, 0);
  const rs = (x) => `₹${Math.round(x).toLocaleString("en-IN")}`;
  return (
    <div className="stack">
      <form className="grid-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10, alignItems: "end" }} onSubmit={add}>
        <label className="field">{t("pl_date")}<input className="control" type="date" max={today} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} required /></label>
        <label className="field">{t("pl_work")}<select className="control" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{KINDS.map((k) => <option key={k} value={k}>{t(`dk_${k}`)}</option>)}</select></label>
        <label className="field">{t("pl_note")}<input className="control" maxLength={200} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
        <label className="field">{f.kind === "sale" ? t("pl_got") : t("pl_spent")}<input className="control" type="number" min="0" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></label>
        <button className="btn" type="submit">{t("pl_add")}</button>
      </form>
      {rows.length > 0 && (
        <div className="kv"><span>{t("pl_totalSpent")}</span><span>{rs(spent)}</span><span>{t("pl_totalGot")}</span><span>{rs(earned)}</span></div>
      )}
      {rows.length ? (
        <ul className="plain-list">{rows.map((r) => (
          <li key={r.id}>
            <strong>{new Date(r.date + "T00:00:00").toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" })}</strong> · {t(`dk_${r.kind}`)}{r.note ? `: ${r.note}` : ""}{r.amount ? ` · ${rs(r.amount)}` : ""}
            <button className="btn btn-quiet" aria-label={t("pl_delete")} onClick={() => save(rows.filter((x) => x.id !== r.id))}><Trash2 size={14} /></button>
          </li>
        ))}</ul>
      ) : <p className="muted">{t("pl_diaryEmpty")}</p>}
      <p className="muted">{t("pl_diaryPrivate")}</p>
    </div>
  );
}

/* ── Crop guide: every sourced card and weather rule for the crop ─────── */
const KIND_ORDER = ["practice", "nutrient", "water", "disorder", "pest", "disease"];

function Guide({ crop }) {
  const { t, language } = useLanguage();
  const { data, error } = useJSON(`/api/farmer/guide?crop=${crop}`);
  if (error) return <div className="msg msg-error">{error}</div>;
  if (!data) return <p className="muted">{t("loading")}</p>;
  const groups = KIND_ORDER.map((k) => [k, data.cards.filter((c) => c.kind === k)]).filter(([, c]) => c.length)
    .concat([["other", data.cards.filter((c) => !KIND_ORDER.includes(c.kind))]]).filter(([, c]) => c.length);
  return (
    <div className="stack">
      <h3>{t("pl_whenWeather")}</h3>
      <ul className="plain-list">{data.weather_rules.map((r, i) => (
        <li key={i}><span><strong>{t(`s_${r.hazard}`, {}) !== `s_${r.hazard}` ? t(`s_${r.hazard}`) : r.hazard}{r.stage !== "*" ? ` · ${t(r.stage)}` : ""}:</strong> {language === "ml" && r.advice_ml ? r.advice_ml : r.advice} <span className="muted">({r.source})</span></span></li>
      ))}</ul>
      {groups.map(([kind, cards]) => (
        <div key={kind}>
          <h3>{t(`kind_${kind}`)}</h3>
          {cards.map((c) => (
            <details className="watch" key={c.id}>
              <summary><strong>{c.title}</strong>{c.stages.length > 0 && <span className="muted"> · {c.stages.map((s) => t(s)).join(", ")}</span>}</summary>
              <p>{c.text}</p><p className="muted">{c.source}</p>
            </details>
          ))}
        </div>
      ))}
      {language !== "en" && <p className="muted">{t("pl_guideEnglish")}</p>}
    </div>
  );
}

const SCHEMES = [
  ["PM-KISAN", "Income support of ₹6,000 a year in three instalments for land-holding farmer families.", "https://pmkisan.gov.in"],
  ["PM Fasal Bima Yojana", "Crop insurance against weather and pest losses; farmer premium 2% for kharif crops. Report losses within 72 hours (call 14447).", "https://pmfby.gov.in"],
  ["Kisan Credit Card", "Short-term crop loans at concessional interest through banks and cooperatives.", null],
  ["Soil Health Card", "Free soil test with fertiliser recommendations for your field.", "https://soilhealth.dac.gov.in"],
  ["AIMS Kerala", "Kerala Agriculture Department portal for state schemes, crop insurance and loss claims.", "https://aims.kerala.gov.in"],
];

export default function FarmPlanner({ field, setField, forecast, profile, initialTab }) {
  const { locale, t, place } = useLanguage();
  const [tab, setTab] = useState(initialTab || "week");
  const crop = field.crop || "rice";
  const rice = crop === "rice";
  const stage = forecast?.data?.days?.[0]?.rice_stage || null;
  const TABS = ["week", "field", ...(rice ? ["calendar"] : []), "water", "pests", "guide", "inputs", "diary", "schemes"];
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("planner")}</h1>
          <p>{t(`crop_${crop}`)} · {field.coords ? t("yourField") : place(field.location)}{field.sowing ? ` · ${t("sownOn", { date: new Date(field.sowing + "T00:00:00").toLocaleDateString(locale, { day: "numeric", month: "short" }) })}` : ""}</p>
        </div>
      </div>
      {!field.sowing && rice && <div className="msg"><Info size={16} />{t("pl_setSowing")}</div>}
      <div className="tabs" role="tablist">{TABS.map((id) => <button key={id} role="tab" className="tab" aria-selected={tab === id} onClick={() => setTab(id)}>{t(`pt_${id}`)}</button>)}</div>
      <div className="panel"><div className="panel-body">
        {tab === "week" && <Week field={field} forecast={forecast} locale={locale} />}
        {tab === "calendar" && rice && <Calendar field={field} locale={locale} />}
        {tab === "water" && <Water field={field} locale={locale} />}
        {tab === "pests" && <CropWatch crop={crop} stage={rice ? stage : null} />}
        {tab === "guide" && <Guide crop={crop} />}
        {tab === "field" && <FieldDetails field={field} setField={setField} />}
        {tab === "inputs" && <Fertiliser profile={profile} field={field} crop={crop} />}
        {tab === "diary" && <Diary locale={locale} />}
        {tab === "schemes" && (
          <div>{SCHEMES.map(([name, what, url]) => (
            <div className="hz" key={name} style={{ gridTemplateColumns: "minmax(160px,1fr) 3fr auto" }}>
              <strong style={{ fontWeight: 600 }}>{name}</strong><span className="muted" style={{ fontSize: "0.88rem" }}>{what}</span>
              {url ? <a className="btn btn-quiet" href={url} target="_blank" rel="noopener noreferrer">Open<ExternalLink size={14} /></a> : <span className="muted">Any bank</span>}
            </div>
          ))}<p className="muted" style={{ marginTop: 10 }}>Eligibility and amounts change; check the official site before applying.</p></div>
        )}
      </div></div>
    </>
  );
}
