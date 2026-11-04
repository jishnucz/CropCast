/** Accuracy: verification of the forecast post-processing. Every number comes from /api/research/results
 * (research/results/metrics.json, written by `python -m research.evaluate`). */
import { useEffect, useState } from "react";
import { Info, AlertTriangle } from "lucide-react";
import { LineChart, Legend, ReliabilityChart } from "./charts";
import { getJSON } from "../api";
import PlainAccuracy from "./PlainAccuracy";
import LiveRecord from "./LiveRecord";

const METHODS = {
  climatology: ["Climatology, 1991–2020", "#9aa6b2"], raw_gfs: ["GFS, uncorrected", "#c08a1e"], raw_ecmwf: ["ECMWF, uncorrected", "#5b7fa6"],
  raw_icon: ["ICON, uncorrected", "#8b78b0"], raw_mean: ["Mean of the three, uncorrected", "#7d8a96"], raw_ens: ["Three-model ensemble, uncorrected", "#7fa8cf"],
  mos: ["Linear MOS", "#b8461b"], lgbm: ["LightGBM quantile", "#15212c"], qrnn: ["Quantile neural network", "#9a4f8c"], transformer: ["Model-token Transformer", "#1f7a74"],
};
const TRAINED = ["mos", "lgbm", "qrnn", "transformer"];
const VAR = { tmax: "Daytime high", tmin: "Night low", precip: "Rainfall" };
const EVENT = { heavy_rain_64: "Rain 64.5 mm+", rain_35: "Rain 35.5 mm+", heat_35: "Heat 35 °C+", heat_36: "Heat 36 °C+", dry_day: "Dry day" };
const STAGE = { Germination: "Germination", Vegetative: "Vegetative", Panicle: "Panicle initiation to booting", Flowering: "Flowering", GrainFilling: "Grain filling", Maturity: "Maturity" };

const f2 = (x) => (x == null || Number.isNaN(x) ? "–" : x.toFixed(2));
const pct = (x) => (x == null || Number.isNaN(x) ? "–" : `${(x * 100).toFixed(1)}%`);
const name = (m) => METHODS[m]?.[0] || m;
const color = (m) => METHODS[m]?.[1] || "#6b7885";
const pval = (p) => (p == null ? "–" : p < 0.001 ? "< 0.001" : p.toFixed(3));

function Table({ head, rows, right = [] }) {
  return (
    <div className="scroll-x">
      <table className="table">
        <thead><tr>{head.map((h, i) => <th key={h} className={right.includes(i) ? "r" : undefined}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className={r.best ? "is-best" : undefined}>{r.cells.map((c, j) => <td key={j} className={right.includes(j) ? "r" : undefined}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

const DIRECT = { raw_ens: "Uncorrected ensemble", qrnn_quantiles: "From QRNN quantiles", mos_quantiles: "From MOS quantiles",
  logistic: "Logistic regression (direct)", lgbm_clf: "LightGBM classifier (direct)" };

/** Follow-up experiment: direct hazard-probability models and the MOS+QRNN average (research/experiments.py). */
function Experiments() {
  const [x, setX] = useState(null);
  useEffect(() => { getJSON("/api/research/experiments").then(setX).catch(() => setX(false)); }, []);
  if (!x) return null;
  const hz = Object.keys(x.hazards);
  return (
    <>
      <Section title="Improving the hazard warnings" note="Chances read off a 5–95% forecast range cannot go below 2.5%, which hurts rare events. Models that predict each hazard's probability directly were tested with the same cross-validation. Brier skill, ROC AUC in brackets; highlighted: used by the app.">
        <div className="panel">
          <Table head={["Hazard", "How often", ...Object.values(DIRECT)]} right={[1, 2, 3, 4, 5, 6]}
            rows={hz.map((h) => { const r = x.hazards[h];
              return { cells: [EVENT[h] || h, pct(r.base_rate), ...Object.keys(DIRECT).map((m) => {
                const v = r.methods[m]; const used = (x.deployed_event_models[h] || "qrnn_quantiles") === m;
                return <span style={used ? { fontWeight: 700, color: "var(--rain)" } : undefined}>{f2(v?.bss_vs_clim)} ({f2(v?.auc)})</span>; })] }; })} />
          <div className="panel-foot muted">
            {hz.map((h) => { const m = x.deployed_event_models[h]; const s = m && x.hazard_significance?.[h]?.[`${m}_vs_qrnn_quantiles`];
              if (!s) return m ? <div key={h}>{EVENT[h]}: {DIRECT[m] || m} (highest Brier skill in cross-validation).</div> : null;
              return <div key={h}>{EVENT[h]}: {DIRECT[m]} lowers the Brier score by {f2(-s.mean_diff * 1000)} ×10⁻³ against QRNN quantiles (95% interval {f2(-s.ci95[1] * 1000)} to {f2(-s.ci95[0] * 1000)}, Diebold–Mariano p {pval(s.dm_p)}).</div>; })}
          </div>
        </div>
      </Section>
      <Section title="Averaging two methods" note="Quantile average of linear MOS and the QRNN, against each alone (CRPS, skill in brackets).">
        <div className="panel">
          <Table head={["Variable", "Linear MOS", "QRNN", "MOS + QRNN average", "Average vs QRNN, p"]} right={[1, 2, 3, 4]}
            rows={Object.entries(x.combination).map(([v, r]) => ({ cells: [VAR[v], ...["mos", "qrnn", "mos_qrnn_avg"].map((m) => `${f2(r[m].crps)} (${pct(r[m].crpss_vs_clim)})`),
              `${f2(x.combination_significance_vs_qrnn[v].mean_diff)}, ${pval(x.combination_significance_vs_qrnn[v].dm_p)}`] }))} />
        </div>
      </Section>
    </>
  );
}

/** ERA5-trained vs IMD-gauge-trained rain models (research/rain_truth.py). */
function RainTruth() {
  const [r, setR] = useState(null);
  useEffect(() => { getJSON("/api/research/rain-truth").then(setR).catch(() => setR(false)); }, []);
  if (!r) return null;
  const refs = [["station", "Station gauge"], ["imd", "IMD gauge grid"], ["era5", "ERA5"]];
  const ms = ["mos", "lgbm", "qrnn", "transformer"].filter((m) => r.verified_against.imd.scores[`${m}_era5`]);
  return (
    <Section title="Which rain should the model learn from?" note={`Each method trained twice with the same cross-validation (${r.period[0]} to ${r.period[1]}): once on ERA5 rain, once on IMD rain-gauge data, then scored against each reference. CRPS, lower is better; p = Diebold–Mariano test against the station.`}>
      <div className="panel">
        <Table head={["Method", ...refs.map(([, n]) => `${n}: ERA5-trained → gauge-trained`), "p (station)"]} right={[1, 2, 3, 4]}
          rows={ms.map((m) => ({ best: false, cells: [name(m), ...refs.map(([k]) => {
            const s = r.verified_against[k].scores, a = s[`${m}_era5`]?.crps, b = s[`${m}_imd`]?.crps;
            return <span style={b < a ? { fontWeight: 700 } : undefined}>{f2(a)} → {f2(b)}</span>;
          }), pval(r.verified_against.station.imd_trained_vs_era5_trained?.[m]?.dm_p)] }))} />
        <div className="panel-foot muted">Each model is best at whatever it learned from. Against real rain (the station and IMD gauges) the gauge-trained models do better, so the app's rain forecast learns from IMD gauges.</div>
      </div>
    </Section>
  );
}

const Section = ({ title, note, children }) => (
  <section className="section"><div className="section-head"><h2>{title}</h2>{note && <p>{note}</p>}</div>{children}</section>
);

export default function AnalysisResearch() {
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    getJSON("/api/research/results").then(setRes).catch((e) => setErr(e.message));
  }, []);

  const head = (
    <div className="pagehead"><div>
      <h1>How accurate is it?</h1>
      <p>Every number on this page is read from the evaluation results file, regenerated whenever the models are retrained.</p>
    </div></div>
  );
  if (err) return <>{head}<div className="msg msg-error"><AlertTriangle size={16} />Results could not be loaded: {err}.</div></>;
  if (!res) return <>{head}<div className="msg msg-plain">Loading results…</div></>;
  if (!res.best_method) return <>{head}<div className="msg msg-warn"><Info size={16} />The full evaluation is still running. This page fills in when it finishes and the models are redeployed.</div></>;

  const d = res.data, best = { ...res.best_method, ...(res.in_use || {}) };
  const rainOnGauges = res.rain_target && res.rain_target !== "ERA5";
  const methodsIn = (o) => Object.keys(METHODS).filter((m) => o?.[m]);

  return (
    <>
      {head}
      <PlainAccuracy res={res} />
      <LiveRecord />
      <h2 style={{ marginTop: 24 }}>Details for researchers</h2>
      <p className="prose">
        Every method was tested on {d.rows.toLocaleString()} past forecasts for {d.locations} locations, {d.start} to {d.end}, {d.leads[0]} to {d.leads[d.leads.length - 1]} days ahead,
        always on months it had not been trained on ({d.cv}). CRPS is the average forecast error, counting the whole forecast range (°C or mm, lower is better).
        Skill compares it with simply using the 1991–2020 average for that day: 0% is no better than the average and 100% would be perfect.
      </p>

      <div className="figures">
        {Object.keys(res.scores).map((v) => {
          const s = res.scores[v], b = s[best[v]]?.crps, ec = s.raw_ecmwf?.crps, en = s.raw_ens?.crps;
          const cut = (ref) => (b != null && ref ? `${Math.round((1 - b / ref) * 100)}%` : "–");
          return (
            <div className="figure" key={v}>
              <span className="big">{cut(ec)} less error</span>
              <span className="lbl"><strong>{VAR[v]}</strong>: CRPS {f2(b)} with {name(best[v])}, against {f2(ec)} for uncorrected ECMWF and {f2(en)} for the uncorrected three-model ensemble ({cut(en)} less). Skill against the 1991–2020 average: {pct(s[best[v]]?.crpss_vs_clim)}.</span>
            </div>
          );
        })}
      </div>

      {Object.entries(res.scores).map(([v, ms]) => {
        const shown = ["climatology", "raw_ens", "raw_ecmwf", ...TRAINED].filter((m) => ms[m]);
        return (
          <Section key={v} title={VAR[v]} note={v === "precip" && rainOnGauges
            ? "Scored against ERA5. The highlighted method is the one the app uses, but the app's copy learns from IMD rain gauges, not ERA5 (see 'Which rain should the model learn from?')."
            : "Error by lead time (CRPS, lower is better) and overall scores. The highlighted row is the method the app uses."}>
            <div className="grid-2">
              <div className="panel"><div className="panel-body">
                <LineChart xLabel="days ahead" yLabel="CRPS" series={shown.map((m) => ({ label: name(m), color: color(m), width: m === best[v] ? 3 : 1.4,
                  points: Object.entries(ms[m].by_lead || {}).map(([l, x]) => [Number(l), x?.crps]).filter((p) => p[1] != null) }))} />
                <Legend items={shown.map((m) => ({ label: name(m), color: color(m) }))} />
              </div></div>
              <div className="panel">
                <Table head={["Method", "CRPS", "Skill", "MAE", "Bias", "90% range hit"]} right={[1, 2, 3, 4, 5]}
                  rows={methodsIn(ms).map((m) => ({ best: m === best[v], cells: [name(m), f2(ms[m].crps), pct(ms[m].crpss_vs_clim), f2(ms[m].mae), f2(ms[m].bias),
                    m.startsWith("raw_") && m !== "raw_ens" ? "single value" : pct(ms[m].coverage90)] }))} />
              </div>
            </div>
          </Section>
        );
      })}

      {/* Rain against IMD's gridded rain and the gauges is in <RainTruth /> below, on the gauges' 08:30-08:30 window. The
          calendar-day forecasts in metrics.json are not compared with 24 h totals to 08:30 IST (audit Q, risk 7). */}

      {res.vs_station && (
        <Section title="Checked against three IMD weather stations" note={`IMD's synoptic stations at Palakkad, Thrissur and Coimbatore measure real temperature, independent of ERA5. ${res.vs_station.period?.[0]} to ${res.vs_station.period?.[1]}, about ${res.vs_station.n_days?.tmax} days. Skill against ERA5's 1991–2020 average at each station point; mean absolute error of the most likely value in brackets. Rain is compared on the gauges' own 08:30–08:30 window in the next section.`}>
          <div className="panel">
            <Table head={["Method", ...["tmax", "tmin"].map((v) => VAR[v])]} right={[1, 2]}
              rows={["raw_ens", ...TRAINED].filter((m) => res.vs_station.scores.tmax?.[m]).map((m) => ({ best: false,
                cells: [name(m), ...["tmax", "tmin"].map((v) => { const s = res.vs_station.scores[v]?.[m];
                  return <span style={best[v] === m ? { fontWeight: 700, color: "var(--rain)" } : undefined}>{pct(s?.crpss_vs_clim)} ({f2(s?.mae)})</span>; })] }))} />
            <div className="panel-foot muted">
              ERA5 against these stations: daytime high r = {f2(res.vs_station.era5_vs_station?.tmax?.r)}, night low r = {f2(res.vs_station.era5_vs_station?.tmin?.r)},
              rainfall r = {f2(res.vs_station.era5_vs_station?.precip?.r)} (ERA5 rain {f2(-res.vs_station.era5_vs_station?.precip?.bias)} mm/day drier). Blue: method the app uses.
            </div>
          </div>
        </Section>
      )}

      <RainTruth />

      <Section title="Are the hazard warnings reliable?" note="Brier skill against the long-term average (higher is better), ROC AUC in brackets. In the diagrams, a reliable warning sits on the dashed line.">
        <div className="panel">
          <Table head={["Hazard", "How often", "Cases", "Uncorrected", ...TRAINED.map(name)]} right={[1, 2, 3, 4, 5, 6, 7]}
            rows={Object.entries(res.events).map(([e, r]) => ({ cells: [EVENT[e] || e, pct(r.base_rate), r.n_events?.toLocaleString(), ...["raw_ens", ...TRAINED].map((m) => `${f2(r.methods[m]?.bss_vs_clim)} (${f2(r.methods[m]?.auc)})`)] }))} />
        </div>
        <div className="grid-3">
          {["rain_35", "heat_35", "dry_day"].filter((e) => res.events[e]).map((e) => {
            const v = res.events[e].variable;
            const ms = ["raw_ens", "mos", best[v]].filter((m, i, a) => a.indexOf(m) === i && res.events[e].methods[m]);
            return (
              <div className="panel" key={e}><div className="panel-head"><h3>{EVENT[e]}</h3></div><div className="panel-body">
                <ReliabilityChart series={ms.map((m) => ({ label: name(m), color: color(m), points: (res.events[e].methods[m].reliability || []).filter((b) => b.n >= 20 && b.o_freq != null).map((b) => [b.p_mean, b.o_freq]) }))} />
                <Legend items={ms.map((m) => ({ label: name(m), color: color(m) }))} />
              </div></div>
            );
          })}
        </div>
      </Section>

      <Experiments />

      <Section title="Warnings for each rice stage" note="Only the days in each stage, scored for the hazard that matters in that stage (Brier skill).">
        <div className="panel">
          <Table head={["Stage", "Hazard", "Days", "Cases", "Uncorrected", ...TRAINED.map(name)]} right={[2, 3, 4, 5, 6, 7, 8]}
            rows={Object.entries(res.stage_events || {}).map(([s, r]) => ({ cells: [STAGE[s] || s, EVENT[r.event], r.n_days?.toLocaleString(), r.n_events, f2(r.methods.raw_ens?.bss_vs_clim), ...TRAINED.map((m) => f2(r.methods[m]?.bss_vs_clim))] }))} />
          {res.stage_events_skipped && Object.keys(res.stage_events_skipped).length > 0 && (
            <div className="panel-foot muted">Not scored, fewer than 30 cases in the record: {Object.entries(res.stage_events_skipped).map(([s, r]) => `${STAGE[s] || s}, ${(EVENT[r.event] || r.event).toLowerCase()} (${r.n_events})`).join("; ")}.</div>
          )}
        </div>
      </Section>

      <Section title="Is the difference real?" note="Mean daily CRPS difference between two methods; negative means the first is better. Highlighted rows: the 95% interval stays below zero.">
        <div className="panel">
          <Table head={["Comparison", "Variable", "Mean difference", "95% interval", "Diebold–Mariano p", "Days"]} right={[2, 4, 5]}
            rows={Object.entries(res.significance || {}).flatMap(([cmp, byVar]) => Object.entries(byVar).map(([v, s]) => {
              const [a, b] = cmp.split("_vs_");
              return { best: s.ci95?.[1] < 0, cells: [`${a === "best" ? "Method in use" : name(a)} vs ${name(b)}`, VAR[v], f2(s.mean_diff), `${f2(s.ci95?.[0])} to ${f2(s.ci95?.[1])}`, pval(s.dm_p), s.n_days] };
            }))} />
        </div>
      </Section>

      <Section title="Other checks" note="Scores against NASA POWER instead of ERA5, and a strict test that trains on data before 2026 and forecasts 2026.">
        <div className="grid-2">
          {res.scores_vs_nasa_power && (
            <div className="panel"><div className="panel-head"><h3>Against NASA POWER (CRPS)</h3></div>
              <Table head={["Method", ...Object.keys(res.scores_vs_nasa_power).map((v) => VAR[v])]} right={[1, 2, 3]}
                rows={["climatology", "raw_ens", ...TRAINED].map((m) => ({ best: false, cells: [name(m), ...Object.values(res.scores_vs_nasa_power).map((x) => f2(x[m]?.crps))] }))} /></div>
          )}
          {res.chronological_2026 && (
            <div className="panel"><div className="panel-head"><h3>Trained before 2026, tested on 2026 (skill)</h3></div>
              <Table head={["Method", ...Object.keys(res.chronological_2026).map((v) => VAR[v])]} right={[1, 2, 3]}
                rows={["raw_ens", ...TRAINED].map((m) => ({ best: false, cells: [name(m), ...Object.values(res.chronological_2026).map((x) => pct(x[m]?.crpss_vs_clim))] }))} /></div>
          )}
        </div>
      </Section>
    </>
  );
}
