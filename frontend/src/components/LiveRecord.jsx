/** The live record: forecasts archived as they were issued, checked against the IMD station reports that came in later
 * (/api/verify/*, research/verify). Nothing here is estimated: a forecast waits until its report arrives. Summaries
 * follow the minimum-sample rules (hidden under 30 days, "early" under 90; docs/audit/N_operational_dashboard.md). */
import { useEffect, useState } from "react";
import { getJSON } from "../api";

const MODEL = { served: "CropCast (what the app showed)", gfs_seamless: "GFS, uncorrected", ecmwf_ifs025: "ECMWF, uncorrected",
  icon_seamless: "ICON, uncorrected", "shadow:mos": "Linear MOS (research only, no station calibration)",
  "shadow:lgbm": "LightGBM (research only, no station calibration)", "shadow:qrnn": "Quantile neural network (research only, no station calibration)",
  "shadow:transformer": "Transformer (research only, no station calibration)" };
const VAR = {
  "precip|RAIN_0830": "Rain, 08:30 to 08:30 IST (mm)", "tmax|TMAX_SYNOP12": "Daytime high, to 17:30 IST (°C)",
  "tmin|TMIN_SYNOP03": "Night low, to 08:30 IST (°C)", "tmax|TMAX_ISTDAY": "Daytime high, calendar day (°C)",
  "tmin|TMIN_ISTDAY": "Night low, calendar day (°C)", "rh|INST_12UTC": "Humidity at 17:30 IST (%)", "wind|INST_12UTC": "Wind at 17:30 IST (m/s)",
};
const ALERT = { station_silent: "Station stopped reporting", grid_cell_changed: "Model grid cell changed",
  model_missing: "Model run missing from the archive", bias_shift: "Forecast bias shifted",
  coverage_drift: "The 80% range no longer holds 70–90% of the time" };
const SOURCE = { rain_gauge: ["Measured", "rain gauge"], station_direct: ["Measured", "station"],
  reanalysis: ["ERA5 estimate", "reanalysis"], satellite_estimate: ["Satellite estimate", "IMERG Late"] };
const name = (m) => MODEL[m] || (m?.startsWith("legacy:") ? `Earlier model (${m.slice(7)})` : m);
const n1 = (x) => (x == null ? "–" : x.toFixed(1));
const STATIONS = ["Palakkad", "Thrissur", "Coimbatore"];

// why a reference's report for yesterday may not be there yet
const LATE = { ogimet: "No station report for {d} has arrived yet",
  era5: "ERA5 for {d} has not arrived yet: it comes about 5 days late",
  imerg_late: "IMERG Late rain for {d} has not arrived yet: the day's 24 hours end at 08:30 IST the next morning, and IMERG Late follows about half a day later" };

function Yesterday({ day }) {
  const rows = day.observations.filter((o) => VAR[`${o.variable}|${o.window}`]);
  if (!rows.length) return <p className="muted">{(LATE[day.reference] || LATE.ogimet).replace("{d}", day.date)}{day.forecasts_awaiting ? ` (${day.forecasts_awaiting} forecasts are waiting for it)` : ""}.</p>;
  return (
    <div className="grid-3">
      {rows.map((o) => (
        <div className="panel" key={`${o.variable}${o.window}`}><div className="panel-body stack">
          <strong>{VAR[`${o.variable}|${o.window}`]}</strong>
          <div>{(SOURCE[o.category] || SOURCE.station_direct)[0]}: <strong>{n1(o.observed)}</strong> <span className="muted">({(SOURCE[o.category] || SOURCE.station_direct)[1]}{o.revision > 1 ? `, corrected report ${o.revision}` : ""})</span></div>
          {o.forecasts.length ? (
            <table className="table"><tbody>{o.forecasts.map((f, i) => (
              <tr key={i}><td>{name(f.model_name)}{f.match_class !== "exact" ? " *" : ""}</td><td className="r">{n1(f.value)}</td>
                <td className="r muted">{f.error == null ? "" : `${f.error > 0 ? "+" : ""}${f.error.toFixed(1)}`}</td></tr>))}</tbody></table>
          ) : <p className="muted">No forecast issued the day before was archived for this.</p>}
        </div></div>
      ))}
    </div>
  );
}

function Summary({ data, approx }) {
  const rows = (data?.rows || []).filter((r) => VAR[`${r.variable}|${r.accumulation_window}`]);  // one window per row, never pooled
  if (!rows.length) return null;
  return (
    <div className="scroll-x">
      <table className="table">
        <thead><tr><th>Forecast</th><th>Weather</th><th className="r">Days</th><th className="r">Typical error</th><th className="r">Bias</th><th className="r">80% range held</th></tr></thead>
        <tbody>{rows.map((r, i) => {
          const hidden = r.sample_rule === "hidden";
          return (
            <tr key={i} style={r.sample_rule === "early" ? { color: "var(--ink-3)" } : undefined}>
              <td>{name(r.model_name)}{approx ? " *" : ""}</td><td>{VAR[`${r.variable}|${r.accumulation_window}`]}</td><td className="r">{r.n_days}</td>
              <td className="r">{hidden ? "–" : `${n1(r.mae)}${r.mae_ci ? ` (${n1(r.mae_ci[0])}–${n1(r.mae_ci[1])})` : ""}`}</td>
              <td className="r">{hidden ? "–" : `${r.bias > 0 ? "+" : ""}${n1(r.bias)}`}</td>
              <td className="r">{hidden || r.coverage80 == null ? "–" : `${Math.round(r.coverage80 * 100)}%`}</td>
            </tr>);
        })}</tbody>
      </table>
    </div>
  );
}

export default function LiveRecord() {
  const [st, setSt] = useState(null);
  const [loc, setLoc] = useState("Palakkad");
  const [ref, setRef] = useState("ogimet");
  const [day, setDay] = useState(null);
  const [exact, setExact] = useState(null);
  const [approx, setApprox] = useState(null);
  useEffect(() => { getJSON("/api/verify/status").then(setSt).catch(() => setSt(false)); }, []);
  useEffect(() => {
    getJSON(`/api/verify/daily?location=${loc}&reference=${ref}`).then(setDay).catch(() => setDay(null));
    getJSON(`/api/verify/summary?lead=1&lead_type=issue&location=${loc}&reference=${ref}&group_by=model_name,variable,accumulation_window`).then(setExact).catch(() => setExact(null));
    if (ref === "ogimet") getJSON(`/api/verify/summary?lead=1&lead_type=issue&location=${loc}&match_class=TEMP_DAY_APPROX&group_by=model_name,variable,accumulation_window`).then(setApprox).catch(() => setApprox(null));
    else setApprox(null);  // ERA5 is hourly (the IST-day temperature is compared on its exact window); IMERG is rain only
  }, [loc, ref]);
  const locs = ref === "ogimet" ? STATIONS : Object.keys(st?.record_start || {});
  if (st === false) return null;
  return (
    <section className="section">
      <div className="section-head"><h2>The live record</h2>
        <p>Every forecast is saved when it is made and checked against the IMD station report when that arrives. Nothing is filled in: a forecast waits for its report.
          {st && ` Record since ${st.record_start?.[loc] || "–"} at ${loc}; ${st.verified.toLocaleString()} forecasts checked so far, ${st.awaiting.toLocaleString()} waiting for their report; ${st.runs_archived.toLocaleString()} model runs archived.`}</p></div>
      <div className="chip-row" role="group" aria-label="Checked against">
        <button className="chip" aria-pressed={ref === "ogimet"} onClick={() => { setRef("ogimet"); if (!STATIONS.includes(loc)) setLoc("Palakkad"); }}>IMD station reports</button>
        <button className="chip" aria-pressed={ref === "era5"} onClick={() => setRef("era5")}>ERA5 reanalysis, every location (a model estimate, not a measurement)</button>
        <button className="chip" aria-pressed={ref === "imerg_late"} onClick={() => setRef("imerg_late")}>IMERG satellite rain, every location (an estimate, not a gauge)</button>
      </div>
      <div className="chip-row" role="group" aria-label="Location" style={{ marginTop: 8 }}>
        {locs.map((s) => <button key={s} className="chip" aria-pressed={s === loc} onClick={() => setLoc(s)}>{s}</button>)}
      </div>
      {day && <><h3 style={{ marginTop: 14 }}>Yesterday ({day.date}): what was forecast the day before, and {ref === "ogimet" ? "what the station measured" : ref === "era5" ? "the ERA5 estimate" : "the satellite estimate"}</h3><Yesterday day={day} /></>}
      <h3 style={{ marginTop: 18 }}>So far, one day ahead</h3>
      <Summary data={exact} />
      <Summary data={approx} approx />
      {![exact, approx].some((d) => (d?.rows || []).some((r) => r.sample_rule !== "hidden")) && st?.record_start?.[loc] && (
        <p className="muted">No accuracy numbers yet: they appear once a forecast has 30 checked days, so that a few lucky or unlucky days cannot mislead.
          The record at {loc} began on {st.record_start[loc]}; with station reports the first numbers show from about {new Date(Date.parse(st.record_start[loc]) + 31 * 864e5).toISOString().slice(0, 10)}{ref === "era5" ? ", about 5 days later for ERA5" : ""}.
          The tested accuracy over 2024–2026 is on the accuracy page.</p>)}
      {st?.alerts?.length > 0 && <>
        <h3 style={{ marginTop: 18 }}>Checks that need a look</h3>
        <ul className="stack" style={{ paddingLeft: 18 }}>{st.alerts.map((a, i) => (
          <li key={i}><span className={`tag ${a.level === "red" ? "tag-heat" : "tag-caution"}`}>{a.level === "red" ? "Act" : "Watch"}</span>{" "}
            {ALERT[a.kind] || a.kind}: {a.subject} <span className="muted">(since {a.raised_utc.slice(0, 10)})</span></li>))}</ul>
      </>}
      <p className="muted" style={{ marginTop: 8 }}>
        Typical error is the mean absolute error, with its 95% range once there are enough days. Rows appear after 30 days and are grey until 90.
        A ranking between two models needs at least 90 days and a significant paired test; some differences take years to show (audit Q, risk 9).
        * The app's daytime high and night low are for the calendar day; the station reports them to 17:30 and 08:30 IST, so these are compared separately.
      </p>
    </section>
  );
}
