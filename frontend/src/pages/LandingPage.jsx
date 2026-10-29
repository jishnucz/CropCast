/** Public page. The hero is a live forecast, fetched from the same API the app uses. */
import { useEffect, useState } from "react";
import Logo from "../components/Logo";
import WeekStrip from "../components/WeekStrip";
import { getJSON } from "../api";

const DEMO_PLACE = "Pattambi";

export default function LandingPage({ onGetStarted }) {
  const [live, setLive] = useState(null);
  const [skill, setSkill] = useState(null);

  useEffect(() => {
    getJSON(`/api/forecast/${DEMO_PLACE}?season=Mundakan`).then(setLive).catch(() => setLive(false));
    getJSON("/api/research/results").then((res) => {
      if (!res?.best_method) return;
      setSkill({ data: res.data, rows: Object.entries(res.best_method).map(([v, m]) => ({ v, m, s: res.scores[v][m]?.crpss_vs_clim, raw: res.scores[v].raw_ens?.crpss_vs_clim })) });
    }).catch(() => {});
  }, []);

  const VAR = { tmax: "Daytime high", tmin: "Night low", precip: "Rainfall" };
  const pctTxt = (x) => (x == null ? "–" : `${(x * 100).toFixed(0)}%`);

  return (
    <div>
      <nav className="pub-nav">
        <div className="pub-nav-inner">
          <div className="pub-brand"><Logo size={28} />CropCast</div>
          <div className="pub-links">
            <a className="btn btn-quiet" href="#how">How it works</a>
            <a className="btn btn-quiet" href="#accuracy">Accuracy</a>
            <button className="btn btn-primary" onClick={onGetStarted}>Sign in</button>
          </div>
        </div>
      </nav>

      <header className="wrap hero">
        <div>
          <h1>Know which weather risk is coming to your rice field this week.</h1>
          <p className="hero-lede">
            Six-day chances of heavy rain, heat and dry days, worked out from three global weather models,
            corrected with machine learning, and matched to the growth stage of your crop.
          </p>
          <div className="btn-row">
            <button className="btn btn-primary" onClick={onGetStarted}>Open my forecast</button>
            <a className="btn" href="#accuracy">See how accurate it is</a>
          </div>
        </div>
        <div className="hero-live">
          {live ? <WeekStrip days={live.days} compact /> : <div className="msg msg-plain">{live === false ? "The live forecast could not be loaded right now." : "Loading the live forecast…"}</div>}
          {live && <div className="hero-caption"><span>{live.location}, Mundakan season, issued {live.issued}</span><span>Live data</span></div>}
        </div>
      </header>

      <section id="how" className="band band-paper">
        <div className="wrap">
          <h2>How it works</h2>
          <div className="steps">
            <div className="step"><h3>Three forecasts every day</h3><p>GFS (NOAA), ECMWF IFS and ICON (DWD) forecasts for each location, one to six days ahead.</p></div>
            <div className="step"><h3>Corrected for local bias</h3><p>A model trained on the 2025–2026 forecast record, checked against ERA5, removes each model's local errors and turns them into probability ranges.</p></div>
            <div className="step"><h3>Matched to your crop</h3><p>Your sowing date gives the rice stage on each day, and the app highlights the hazard that hurts that stage most.</p></div>
          </div>
        </div>
      </section>

      <section id="accuracy" className="band">
        <div className="wrap split">
          <div className="stack">
            <h2>Checked against what actually happened</h2>
            <p className="prose">
              Every method was scored on months it never saw during training. Skill is the improvement over the
              1991–2020 average for that day; 0% means no better than the average.
            </p>
          </div>
          <div className="panel">
            <div className="panel-body">
              {skill ? (
                <table className="table">
                  <thead><tr><th>Variable</th><th className="r">Corrected forecast</th><th className="r">Uncorrected models</th></tr></thead>
                  <tbody>{skill.rows.map(({ v, s, raw }) => <tr key={v}><td>{VAR[v]}</td><td className="r"><strong>{pctTxt(s)}</strong></td><td className="r">{pctTxt(raw)}</td></tr>)}</tbody>
                </table>
              ) : <p className="muted">Results appear here once the evaluation has finished running.</p>}
              {skill && <p className="muted" style={{ marginTop: 10 }}>{skill.data.rows.toLocaleString()} forecasts, {skill.data.locations} locations, {skill.data.start} to {skill.data.end}.</p>}
            </div>
          </div>
        </div>
      </section>

      <footer className="foot">
        <div className="wrap"><span>CropCast</span><span>Forecast data: Open-Meteo, ECMWF, NOAA, DWD. Verification: ERA5, IMD gridded rainfall.</span></div>
      </footer>
    </div>
  );
}
