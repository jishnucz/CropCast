/** District map: every forecast location coloured by its highest chance of the chosen hazard in the next six days.
 * Data: /api/forecast/district (live, post-processed GFS/ECMWF/ICON). */
import { useEffect, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Tooltip } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";
import { pct, atLimit } from "./WeekStrip";

const HAZARDS = ["rain_35", "heavy_rain_64", "heat_35", "dry_day"];
const SHORT = { rain_35: "Rain 35.5 mm+", heavy_rain_64: "Rain 64.5 mm+", heat_35: "Heat 35 °C+", dry_day: "Dry day" };
const color = (p) => (p == null ? "#9aa6b2" : p >= 0.6 ? "#b8461b" : p >= 0.3 ? "#c08a1e" : "#46697a");

export default function DistrictMap({ season, onPick }) {
  const { t, locale } = useLanguage();
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState(null);
  const [hazard, setHazard] = useState("rain_35");
  const day = (iso) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString(locale, { weekday: "short", day: "numeric", month: "short" }) : "–");

  useEffect(() => {
    setRows(null); setErr(null);
    getJSON(`/api/forecast/district?season=${season}`)
      .then(setRows).catch((e) => setErr(e.message));
  }, [season]);

  const ok = (rows || []).filter((r) => !r.error);
  const sorted = [...ok].sort((a, b) => (b.peak_hazards[hazard]?.probability ?? 0) - (a.peak_hazards[hazard]?.probability ?? 0));

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("map")}</h1>
          <p>Each circle is a forecast location. Its colour is the highest chance of the chosen hazard in the next six days. Select a location to open its week.</p>
        </div>
        <div className="segmented" role="group" aria-label="Hazard shown">
          {HAZARDS.map((k) => <button key={k} aria-pressed={hazard === k} onClick={() => setHazard(k)}>{SHORT[k]}</button>)}
        </div>
      </div>

      {err && <div className="msg msg-error">The district forecast could not be loaded: {err}.</div>}
      {!rows && !err && <div className="msg msg-plain">Loading forecasts for all locations…</div>}

      {rows && (
        <div className="grid-2">
          <div className="map">
            <MapContainer center={[10.8, 76.55]} zoom={9} style={{ height: "100%", width: "100%" }} scrollWheelZoom={false}>
              <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
              {ok.map((r) => {
                const p = r.peak_hazards[hazard]?.probability;
                return (
                  <CircleMarker key={r.location} center={[r.latitude, r.longitude]} radius={12} eventHandlers={{ click: () => onPick?.(r.location) }}
                    pathOptions={{ color: "#fff", weight: 2, fillColor: color(p), fillOpacity: 0.95 }}>
                    <Tooltip direction="top"><strong>{r.location}</strong>: {pct(p)}, {day(r.peak_hazards[hazard]?.date)}</Tooltip>
                  </CircleMarker>
                );
              })}
            </MapContainer>
          </div>
          <div className="panel">
            <div className="panel-head"><div><h3>{t(hazard)}</h3><p>Ranked by highest chance this week</p></div></div>
            <div className="scroll-x">
              <table className="table">
                <thead><tr><th>Location</th><th className="r">Chance</th><th>Most likely</th><th className="r">Tomorrow</th></tr></thead>
                <tbody>{sorted.map((r) => {
                  const ph = r.peak_hazards[hazard] || {};
                  const d = r.days[0] || {};
                  return (
                    <tr key={r.location}>
                      <td><button className="linkish" onClick={() => onPick?.(r.location)}>{r.location}</button></td>
                      <td className="r"><strong style={{ color: color(ph.probability) }}>{pct(ph.probability)}</strong></td>
                      <td>{atLimit(ph.probability) || (ph.probability ?? 0) < 0.01 ? "–" : day(ph.date)}</td>
                      <td className="r">{d.tmax == null ? "–" : `${Math.round(d.tmax)}°C`}, {d.precip == null ? "–" : `${d.precip.toFixed(0)} mm`}</td>
                    </tr>
                  );
                })}</tbody>
              </table>
            </div>
            {rows.some((r) => r.error) && <div className="panel-foot msg-warn">No forecast right now for {rows.filter((r) => r.error).map((r) => r.location).join(", ")}.</div>}
          </div>
        </div>
      )}
    </>
  );
}
