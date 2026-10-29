/** Help and offline: connection status, the saved forecast, how to read the forecast, and where to get help. */
import { useEffect, useState } from "react";
import { Wifi, WifiOff, Phone, Download } from "lucide-react";

export default function OfflineSettings({ forecast }) {
  const [online, setOnline] = useState(navigator.onLine);
  const [saved, setSaved] = useState(null);
  const [install, setInstall] = useState(null);

  useEffect(() => {
    const on = () => setOnline(true), off = () => setOnline(false);
    const bip = (e) => { e.preventDefault(); setInstall(e); };
    window.addEventListener("online", on); window.addEventListener("offline", off); window.addEventListener("beforeinstallprompt", bip);
    try { setSaved(JSON.parse(localStorage.getItem("cc_last_forecast"))); } catch { setSaved(null); }
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); window.removeEventListener("beforeinstallprompt", bip); };
  }, [forecast?.data]);

  return (
    <>
      <div className="pagehead"><div>
        <h1>Help and offline</h1>
        <p>How the app works without a connection, how to read the forecast, and who to call.</p>
      </div></div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-head"><h2>Connection</h2><span className={`tag ${online ? "tag-calm" : "tag-heat"}`}>{online ? <Wifi size={13} /> : <WifiOff size={13} />}{online ? "Online" : "Offline"}</span></div>
          <div className="panel-body stack">
            <div className="kv">
              <span>Saved forecast</span><span>{saved ? `${saved.data.location}, ${saved.field.season}` : "None yet"}</span>
              <span>Saved at</span><span>{saved ? new Date(saved.savedAt).toLocaleString("en-IN") : "–"}</span>
              <span>Days covered</span><span>{saved ? `${saved.data.days[0].date} to ${saved.data.days[saved.data.days.length - 1].date}` : "–"}</span>
            </div>
            <p className="muted">The last forecast you opened is kept on this device. Without a connection, This week shows that copy with its date. Forecasts older than a day or two should not be relied on.</p>
            {install && <button className="btn" onClick={() => { install.prompt(); setInstall(null); }}><Download size={16} />Install on this device</button>}
          </div>
        </div>

        <div className="panel">
          <div className="panel-head"><h2>Get help</h2></div>
          <div className="panel-body stack">
            <div className="kv">
              <span>Kisan Call Centre (free, all languages)</span><span><a href="tel:18001801551"><Phone size={13} /> 1800-180-1551</a></span>
              <span>Local agriculture office</span><span>Your Krishi Bhavan</span>
            </div>
            <p className="muted">For pest or disease outbreaks, take a sample or photo to the Krishi Bhavan before spraying.</p>
          </div>
        </div>
      </div>

      <section className="section">
        <div className="section-head"><h2>Reading the forecast</h2></div>
        <div className="panel"><div className="panel-body">
          <div className="kv">
            <span>Chance (%)</span><span style={{ fontWeight: 400, textAlign: "left" }}>Out of 100 days with this forecast, about this many had the hazard. 30% is not rare.</span>
            <span>Most likely rain</span><span style={{ fontWeight: 400, textAlign: "left" }}>The middle value: half the time it rains less, half the time more.</span>
            <span>Wet outcome</span><span style={{ fontWeight: 400, textAlign: "left" }}>1 day in 20 is wetter than this (95th percentile).</span>
            <span>Crop stage</span><span style={{ fontWeight: 400, textAlign: "left" }}>Worked out from your sowing date; set it in the bar at the top of the forecast pages.</span>
            <span>Accuracy</span><span style={{ fontWeight: 400, textAlign: "left" }}>Published in the Accuracy page, tested on past seasons the models never saw.</span>
          </div>
        </div></div>
      </section>
    </>
  );
}
