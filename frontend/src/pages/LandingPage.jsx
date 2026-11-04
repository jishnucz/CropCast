/** Public page. The hero is a live forecast, fetched from the same API the app uses. */
import { useEffect, useState } from "react";
import Logo from "../components/Logo";
import WeekStrip from "../components/WeekStrip";
import { getJSON } from "../api";

const DEMO_PLACE = "Pattambi";

export default function LandingPage({ onGetStarted, onOpen }) {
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
            <button className="btn" onClick={onGetStarted}>Sign in</button>
          </div>
        </div>
      </nav>

      <header className="wrap hero">
        <div>
          <h1>Know which weather risk is coming to your field this week, and what to do about it.</h1>
          <p className="hero-lede">
            Six-day chances of heavy rain, heat and dry days for rice, coconut, banana, tapioca and vegetables,
            with the days that are good for spraying, fertiliser and drying, in Malayalam, Tamil, Hindi or English.
          </p>
          <div className="btn-row">
            <button className="btn btn-primary" onClick={onOpen || onGetStarted}>Open my forecast, no sign-up</button>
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
            <div className="step"><h3>Corrected for local bias</h3><p>Models trained on the forecast record since March 2024 remove each forecast's local errors. Rain is learned from IMD rain-gauge data and checked against the IMD weather station at Palakkad.</p></div>
            <div className="step"><h3>Matched to your crop</h3><p>Choose your crop, and for rice your sowing date and variety. The app picks out the hazard that hurts your crop most that week and tells you what to do.</p></div>
          </div>
        </div>
      </section>

      <section id="features" className="band">
        <div className="wrap stack">
          <h2>What you get every morning</h2>
          <div className="grid-3">
            {[
              ["One thing to do", "A single sentence on the most important action for your crop in the next days."],
              ["Field-work days", "Which days are good, uncertain or bad for spraying, fertiliser, and harvest and drying."],
              ["Hazard chances", "Heavy rain, heat and dry days for each of the next six days, compared with what is usual."],
              ["Water needs", "How much water your crop uses this week against the rain that is expected."],
              ["Leaf check", "A photo of a rice leaf checked for blast and brown spot."],
              ["Ask in your language", "Type or speak a question and get an answer that cites the forecast it used."],
            ].map(([h, p]) => <div className="panel" key={h}><div className="panel-body stack" style={{ gap: 6 }}><h3>{h}</h3><p className="muted" style={{ fontSize: "0.9rem" }}>{p}</p></div></div>)}
          </div>
        </div>
      </section>

      <section id="accuracy" className="band band-paper">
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
                <div className="scroll-x"><table className="table">
                  <thead><tr><th>Variable</th><th className="r">Corrected forecast</th><th className="r">Uncorrected models</th></tr></thead>
                  <tbody>{skill.rows.map(({ v, s, raw }) => <tr key={v}><td>{VAR[v]}</td><td className="r"><strong>{pctTxt(s)}</strong></td><td className="r">{pctTxt(raw)}</td></tr>)}</tbody>
                </table></div>
              ) : <p className="muted">Results appear here once the evaluation has finished running.</p>}
              {skill && <p className="muted" style={{ marginTop: 10 }}>{skill.data.rows.toLocaleString()} forecasts, {skill.data.locations} locations, {skill.data.start} to {skill.data.end}.</p>}
            </div>
          </div>
        </div>
      </section>

      <footer className="foot">
        <div className="wrap"><span>CropCast</span><span>Forecast data: Open-Meteo, ECMWF, NOAA, DWD. Verification: ERA5, IMD gridded rainfall, IMD Palakkad station (via NOAA ISD).</span></div>
      </footer>
    </div>
  );
}
