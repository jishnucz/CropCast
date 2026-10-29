/** Farm planner: stage calendar, this week's water balance, a pest scouting guide and an input planner.
 * Data: /api/calendar, /api/water (FAO-56 Kc x ET0 against forecast rain), /api/weather/current. */
import { useEffect, useMemo, useState } from "react";
import { Info, AlertTriangle, ExternalLink } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";

const SOW_DOY = { Virippu: 152, Mundakan: 274 };
const DAY = 86400000;
const stageName = (s) => (s === "GrainFilling" ? "Grain filling" : s);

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

/* ── Calendar ─────────────────────────────────────────────────────────── */
function Calendar({ field, locale }) {
  const { data, error } = useJSON(`/api/calendar?season=${field.season}`);
  if (error) return <div className="msg msg-error">{error}</div>;
  if (!data) return <p className="muted">Loading calendar…</p>;
  const sow = sowingDate(field);
  const today = Math.floor((Date.now() - sow) / DAY) + 1;
  const last = data.stages[data.stages.length - 1].end_day;
  const fmt = (n) => new Date(sow.getTime() + (n - 1) * DAY).toLocaleDateString(locale, { day: "numeric", month: "short" });
  return (
    <div className="stack">
      <div className="stack" style={{ gap: 6 }}>
        <div className="section-head">
          <span>{today < 1 ? "Not sown yet" : today > last ? "Season complete" : <>Day <strong>{today}</strong> of about {last}</>}</span>
          <span className="muted">Sown {sow.toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" })}{field.sowing ? "" : " (usual date)"}; harvest around {fmt(last)}</span>
        </div>
        <div className="season-bar"><i style={{ width: `${Math.max(0, Math.min(100, (today / last) * 100))}%` }} /></div>
      </div>
      <div className="timeline">
        {data.stages.map((s) => {
          const state = today > s.end_day ? "done" : today >= s.start_day ? "now" : "";
          return (
            <div className={`tl-row ${state}`} key={s.stage}>
              <span className="tl-dot" />
              <div><strong>{stageName(s.stage)}</strong><div className="muted">{fmt(s.start_day)} to {fmt(s.end_day)}, days {s.start_day}–{s.end_day}. Watch {s.critical_variable.replace("SoilMoisture", "soil moisture").toLowerCase()}.</div></div>
              <span className={`tag ${s.sensitivity === "High" ? "tag-heat" : s.sensitivity === "Medium" ? "tag-caution" : "tag-calm"}`}>{s.sensitivity} sensitivity</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ── Water balance ────────────────────────────────────────────────────── */
const PERCOLATION = { clay: ["Clay", 1.5], clayloam: ["Clay loam", 3], sandyloam: ["Sandy loam", 6] };

function Water({ field, locale }) {
  const q = new URLSearchParams({ season: field.season, ...(field.sowing ? { sowing_date: field.sowing } : {}),
    ...(field.coords ? { lat: field.coords.lat, lon: field.coords.lon } : { location: field.location }) });
  const { data, error } = useJSON(`/api/water?${q}`);
  const [soil, setSoil] = useState("clayloam");
  if (error) return <div className="msg msg-error"><AlertTriangle size={16} />Water balance unavailable: {error}</div>;
  if (!data) return <p className="muted">Calculating crop water use…</p>;
  const perc = PERCOLATION[soil][1];
  const deficit = data.days.reduce((a, d) => a + (d.deficit ?? 0), 0);
  const total = deficit + perc * data.days.length;
  const f1 = (x) => (x == null ? "–" : x.toFixed(1));
  return (
    <div className="stack">
      <div className="figures">
        <div className="figure"><span className="big">{total.toFixed(0)} mm</span><span className="lbl">water to replace over the next {data.days.length} days, about {(total * 10).toFixed(0)} m³ per hectare</span></div>
        <div className="figure"><span className="big">{data.days.reduce((a, d) => a + (d.etc ?? 0), 0).toFixed(0)} mm</span><span className="lbl">crop water use (evapotranspiration)</span></div>
        <div className="figure"><span className="big">{data.days.reduce((a, d) => a + (d.rain_p50 ?? 0), 0).toFixed(0)} mm</span><span className="lbl">most likely rain in the same days</span></div>
      </div>
      <label className="field" style={{ maxWidth: 260 }}>Soil type, for percolation losses
        <select className="control" value={soil} onChange={(e) => setSoil(e.target.value)}>
          {Object.entries(PERCOLATION).map(([k, [n, v]]) => <option key={k} value={k}>{n}, about {v} mm/day</option>)}
        </select>
      </label>
      <div className="scroll-x">
        <table className="table">
          <thead><tr><th>Day</th><th>Stage</th><th className="r">ET₀</th><th className="r">Kc</th><th className="r">Crop use</th><th className="r">Rain</th><th className="r">Short by</th></tr></thead>
          <tbody>{data.days.map((d) => (
            <tr key={d.date}><td>{new Date(d.date + "T00:00:00").toLocaleDateString(locale, { weekday: "short", day: "numeric" })}</td><td>{stageName(d.stage) || "–"}</td>
              <td className="r">{f1(d.et0)}</td><td className="r">{d.kc ?? "–"}</td><td className="r">{f1(d.etc)}</td><td className="r">{f1(d.rain_p50)}</td><td className="r"><strong>{f1(d.deficit)}</strong></td></tr>
          ))}</tbody>
        </table>
      </div>
      <p className="muted">All values in mm per day. Crop use = FAO-56 rice crop coefficient (Kc) × reference evapotranspiration (ET₀, Open-Meteo); 80% of the forecast median rain counts as effective. Percolation depends on your soil and is added on top.</p>
    </div>
  );
}

/* ── Pest and disease scouting ────────────────────────────────────────── */
// Scouting guide by stage. "humid" marks problems that warm, very humid weather favours.
const WATCH = {
  Germination: [["Seed and seedling rot", "Waterlogged nursery or field; keep drainage open."], ["Rats and birds", "Damage at sowing and early growth."]],
  Vegetative: [["Stem borer", "Dead hearts: central shoot dries and pulls out easily.", false], ["Leaf folder", "Folded leaves with white streaks.", false], ["Leaf blast", "Diamond-shaped grey lesions on leaves.", true], ["Gall midge", "Silver, onion-leaf shoots instead of tillers.", true]],
  Flowering: [["Neck blast", "Neck of the panicle turns dark and breaks.", true], ["Sheath blight", "Grey-green blotches on sheaths near the water line.", true], ["Stem borer", "White ears: empty, upright panicles.", false]],
  GrainFilling: [["Rice bug", "Shrivelled or empty grains, bad smell in the field.", false], ["Brown plant hopper", "Hoppers at the base; circular yellowing patches.", true], ["Sheath blight", "Spreads upward in dense, humid canopies.", true]],
  Maturity: [["Brown plant hopper", "Hopper burn patches before harvest.", true], ["Lodging and grain sprouting", "Heavy rain on a mature crop; harvest early.", false]],
};

function Pests({ stage, location }) {
  const { data: now } = useJSON(`/api/weather/current/${encodeURIComponent(location)}`);
  const humid = now?.success && now.humidity >= 85;
  if (!stage) return <p className="muted">Set your sowing date to see what to scout for at your crop's stage.</p>;
  return (
    <div className="stack">
      <p className="muted">At the {stageName(stage).toLowerCase()} stage, walk the field at least once a week and look for:</p>
      <div>{(WATCH[stage] || []).map(([name, sign, humidFav]) => (
        <div className="hz" key={name} style={{ gridTemplateColumns: "minmax(150px,1fr) 2fr 230px" }}>
          <strong style={{ fontWeight: 600 }}>{name}</strong><span className="muted" style={{ fontSize: "0.86rem" }}>{sign}</span>
          <span>{humidFav && humid ? <span className="tag tag-caution">Humid weather favours it now</span> : null}</span>
        </div>
      ))}</div>
      {now?.success && <p className="muted">Humidity in {now.location} now: {now.humidity}%. Above 85% favours fungal diseases and plant hoppers.</p>}
      <p className="muted">This is a scouting guide, not a forecast. Confirm identification and control measures with the Krishi Bhavan.</p>
    </div>
  );
}

/* ── Input planner ────────────────────────────────────────────────────── */
function Inputs({ profile }) {
  const [v, setV] = useState({ area: profile?.landSize || 1, seed: 80, n: 90, p: 45, k: 45, urea: 266.5, dap: 1350, mop: 1700, seedPrice: 42 });
  const set = (k) => (e) => setV({ ...v, [k]: e.target.value });
  const r = useMemo(() => {
    const a = +v.area || 0;
    const dapKg = (+v.p / 0.46) * a;               // DAP 18-46-0 supplies all the P
    const ureaKg = Math.max(0, (+v.n * a - dapKg * 0.18) / 0.46); // the rest of N from urea (46% N)
    const mopKg = (+v.k / 0.6) * a;                // MOP 60% K2O
    const seedKg = +v.seed * a;
    const cost = { urea: (ureaKg / 45) * v.urea, dap: (dapKg / 50) * v.dap, mop: (mopKg / 50) * v.mop, seed: seedKg * v.seedPrice };
    return { dapKg, ureaKg, mopKg, seedKg, cost, total: Object.values(cost).reduce((x, y) => x + y, 0) };
  }, [v]);
  const rs = (x) => `₹${Math.round(x).toLocaleString("en-IN")}`;
  const num = (k, label, step = 1) => <label className="field">{label}<input className="control" type="number" min="0" step={step} value={v[k]} onChange={set(k)} /></label>;
  return (
    <div className="grid-2">
      <div className="stack">
        <div className="grid-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 10 }}>
          {num("area", "Area (ha)", 0.1)}{num("seed", "Seed (kg/ha)")}{num("n", "N (kg/ha)")}{num("p", "P₂O₅ (kg/ha)")}{num("k", "K₂O (kg/ha)")}
        </div>
        <div className="grid-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 10 }}>
          {num("urea", "Urea, ₹ per 45 kg", 0.5)}{num("dap", "DAP, ₹ per 50 kg")}{num("mop", "MOP, ₹ per 50 kg")}{num("seedPrice", "Seed, ₹ per kg")}
        </div>
        <p className="muted">Defaults: 90:45:45 kg/ha NPK and 80 kg/ha seed for transplanted medium-duration rice. Prices are editable defaults; enter what your shop charges. Follow your soil test card if you have one.</p>
      </div>
      <div className="kv">
        <span>Urea</span><span>{r.ureaKg.toFixed(0)} kg, {rs(r.cost.urea)}</span>
        <span>DAP</span><span>{r.dapKg.toFixed(0)} kg, {rs(r.cost.dap)}</span>
        <span>MOP</span><span>{r.mopKg.toFixed(0)} kg, {rs(r.cost.mop)}</span>
        <span>Seed</span><span>{r.seedKg.toFixed(0)} kg, {rs(r.cost.seed)}</span>
        <span className="total">Total inputs</span><span className="total">{rs(r.total)}</span>
      </div>
    </div>
  );
}

const SCHEMES = [
  ["PM-KISAN", "Income support of ₹6,000 a year in three instalments for land-holding farmer families.", "https://pmkisan.gov.in"],
  ["PM Fasal Bima Yojana", "Crop insurance against weather and pest losses; farmer premium 2% for kharif crops.", "https://pmfby.gov.in"],
  ["Kisan Credit Card", "Short-term crop loans at concessional interest through banks and cooperatives.", null],
  ["Soil Health Card", "Free soil test with fertiliser recommendations for your field.", "https://soilhealth.dac.gov.in"],
  ["AIMS Kerala", "Kerala Agriculture Department portal for state schemes, crop insurance and loss claims.", "https://aims.kerala.gov.in"],
];

export default function FarmPlanner({ field, forecast, profile }) {
  const { locale } = useLanguage();
  const [tab, setTab] = useState("calendar");
  const stage = forecast?.data?.days?.[0]?.rice_stage || null;
  const nowLoc = forecast?.data?.point?.nearest_verified_location || field.location;
  const TABS = [["calendar", "Crop calendar"], ["water", "Water this week"], ["pests", "Pest watch"], ["inputs", "Inputs and cost"], ["schemes", "Schemes"]];
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Farm planner</h1>
          <p>Based on your field settings above: {field.coords ? "your exact location" : field.location}, {field.season} season{field.sowing ? `, sown ${new Date(field.sowing + "T00:00:00").toLocaleDateString(locale, { day: "numeric", month: "short" })}` : ", usual sowing date"}.</p>
        </div>
      </div>
      {!field.sowing && <div className="msg"><Info size={16} />Enter your sowing date in the bar above to get stages and water needs for your own crop.</div>}
      <div className="tabs" role="tablist">{TABS.map(([id, label]) => <button key={id} role="tab" className="tab" aria-selected={tab === id} onClick={() => setTab(id)}>{label}</button>)}</div>
      <div className="panel"><div className="panel-body">
        {tab === "calendar" && <Calendar field={field} locale={locale} />}
        {tab === "water" && <Water field={field} locale={locale} />}
        {tab === "pests" && <Pests stage={stage} location={nowLoc} />}
        {tab === "inputs" && <Inputs profile={profile} />}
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
