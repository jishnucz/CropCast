/** District map: every forecast location coloured by its highest chance of the chosen hazard in the next six days.
 * Data: /api/forecast/district (live, post-processed GFS/ECMWF/ICON). */
import { useEffect, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Tooltip } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";
import { pct, atLimit } from "./WeekStrip";

const HAZARDS = ["rain_35", "heavy_rain_64", "heat_35", "dry_day"];
const color = (p) => (p == null ? "#9aa6b2" : p >= 0.6 ? "#b8461b" : p >= 0.3 ? "#c08a1e" : "#46697a");
// pests and diseases this week's weather favours (rice, KAU bulletin triggers): worst level at each location
const RISK = { high: 0.9, watch: 0.45 };
const riskOf = (r) => Math.max(0, ...(r.disease_risk || []).map((x) => RISK[x.level] || 0));

export default function DistrictMap({ season, onPick }) {
  const { t, locale, place, language } = useLanguage();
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
  const pests = hazard === "pests";
  const value = (r) => (pests ? riskOf(r) : r.peak_hazards[hazard]?.probability);
  const names = (r) => (r.disease_risk || []).map((x) => (language === "ml" ? x.title_ml || x.title : x.title)).join(", ");
  const sorted = [...ok].sort((a, b) => (value(b) ?? 0) - (value(a) ?? 0));

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("map")}</h1>
          <p>{t("mp_intro")}</p>
        </div>
        <div className="segmented" role="group" aria-label={t("mp_hazard")}>
          {HAZARDS.map((k) => <button key={k} aria-pressed={hazard === k} onClick={() => setHazard(k)}>{t(`mp_${k}`)}</button>)}
          <button aria-pressed={pests} onClick={() => setHazard("pests")}>{t("mapPests")}</button>
        </div>
      </div>

      {err && <div className="msg msg-error">{t("mp_error")}: {err}.</div>}
      {!rows && !err && <div className="msg msg-plain">{t("mp_loading")}</div>}

      {rows && (
        <div className="grid-2">
          <div className="map">
            <MapContainer center={[10.8, 76.55]} zoom={9} style={{ height: "100%", width: "100%" }} scrollWheelZoom={false}>
              <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
              {ok.map((r) => {
                const p = value(r);
                return (
                  <CircleMarker key={r.location} center={[r.latitude, r.longitude]} radius={12} eventHandlers={{ click: () => onPick?.(r.location) }}
                    pathOptions={r.outside_district ? { color: "#22323f", weight: 3, dashArray: "4 3", fillColor: color(p), fillOpacity: 0.95 }
                      : { color: "#fff", weight: 2, fillColor: color(p), fillOpacity: 0.95 }}>
                    <Tooltip direction="top"><strong>{place(r.location)}</strong>{r.outside_district && ` (${t("mapStation")})`}:{pests ? (names(r) || t("mapNoPests")) : `${pct(p)}, ${day(r.peak_hazards[hazard]?.date)}`}</Tooltip>
                  </CircleMarker>
                );
              })}
            </MapContainer>
          </div>
          <div className="panel">
            <div className="panel-head"><div><h3>{pests ? t("mapPests") : t(hazard)}</h3><p>{pests ? t("mapPestsNote") : t("mp_ranked")}</p></div></div>
            <div className="scroll-x">
              <table className="table">
                <thead><tr><th>{t("location")}</th><th className="r">{pests ? t("mapRisk") : t("mp_chance")}</th><th>{pests ? t("mapWhat") : t("mp_mostLikely")}</th><th className="r">{t("mp_tomorrow")}</th></tr></thead>
                <tbody>{sorted.map((r) => {
                  const ph = r.peak_hazards[hazard] || {};
                  const d = r.days[0] || {};
                  return (
                    <tr key={r.location}>
                      <td><button className="linkish" onClick={() => onPick?.(r.location)}>{place(r.location)}</button>{r.outside_district && <div className="muted">{t("mapStation")}</div>}</td>
                      {pests ? (<>
                        <td className="r"><strong style={{ color: color(riskOf(r)) }}>{riskOf(r) >= 0.9 ? t("scoutNow") : riskOf(r) > 0 ? t("watchLevel") : "–"}</strong></td>
                        <td>{names(r) || "–"}</td>
                      </>) : (<>
                        <td className="r"><strong style={{ color: color(ph.probability) }}>{pct(ph.probability)}</strong></td>
                        <td>{atLimit(ph.probability) || (ph.probability ?? 0) < 0.01 ? "–" : day(ph.date)}</td>
                      </>)}
                      <td className="r">{d.tmax == null ? "–" : `${Math.round(d.tmax)}°C`}, {d.precip == null ? "–" : `${d.precip.toFixed(0)} mm`}</td>
                    </tr>
                  );
                })}</tbody>
              </table>
            </div>
            {ok.some((r) => r.outside_district) && <div className="panel-foot muted">{t("mapStationNote")}</div>}
            {rows.some((r) => r.error) && <div className="panel-foot msg-warn">{t("mp_noForecast")} {rows.filter((r) => r.error).map((r) => place(r.location)).join(", ")}.</div>}
          </div>
        </div>
      )}
    </>
  );
}
