/** Mark the field on a map: tap once to place it, or tap its corners to draw the boundary (the area is computed).
 * Then shows what the map knows about the place (GET /api/farmer/site): soil, stones, slope, low ground, water nearby. */
import { useEffect, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Polygon, Polyline, useMapEvents } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { LocateFixed, Undo2, Trash2, Check, Layers } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";

const R = 6371008.8;
/** Field area in hectares from [[lat, lon], ...] (same formula as backend/field_site.polygon_area_ha). */
export function areaHa(pts) {
  if (!pts || pts.length < 3) return 0;
  let s = 0;
  pts.forEach(([la1, lo1], i) => {
    const [la2, lo2] = pts[(i + 1) % pts.length];
    s += ((lo2 - lo1) * Math.PI / 180) * (2 + Math.sin(la1 * Math.PI / 180) + Math.sin(la2 * Math.PI / 180));
  });
  return Math.abs((s * R * R) / 2) / 10000;
}
const centroid = (pts) => [pts.reduce((a, p) => a + p[0], 0) / pts.length, pts.reduce((a, p) => a + p[1], 0) / pts.length];
export const UNIT_HA = { cent: 0.004047, acre: 0.4047, ha: 1 };
// seepage + percolation of a puddled rice field, mm/day: lower end of Bouman et al. 2007 (IRRI) ranges, as puddling seals the soil
export const SOIL_PERC = { clay: 1, "silty clay": 2, "sandy clay": 3, "clay loam": 3, "silty clay loam": 3, "sandy clay loam": 5,
  loam: 5, "silt loam": 5, silt: 5, "sandy loam": 10, "loamy sand": 15, sand: 20 };

function Clicks({ onClick }) {
  useMapEvents({ click: (e) => onClick([+e.latlng.lat.toFixed(6), +e.latlng.lng.toFixed(6)]) });
  return null;
}

export default function FieldMap({ field, setField, onClose }) {
  const { t } = useLanguage();
  const [pts, setPts] = useState(field.boundary || []);
  const [pin, setPin] = useState(field.coords ? [field.coords.lat, field.coords.lon] : null);
  const [draw, setDraw] = useState(!!field.boundary?.length);
  const [sat, setSat] = useState(true);
  const [home, setHome] = useState(null); // the chosen place, so the map opens over the farmer's own area
  useEffect(() => {
    getJSON("/api/locations?detail=true", { ttl: 86400000 })
      .then((ls) => { const l = ls.find((x) => x.name === field.location); if (l) setHome([l.latitude, l.longitude]); })
      .catch(() => {});
  }, [field.location]);
  const center = pin || (pts.length ? centroid(pts) : home || [10.775, 76.65]);
  const ha = areaHa(pts);

  const tap = (p) => (draw ? setPts([...pts, p]) : setPin(p));
  const gps = () => navigator.geolocation?.getCurrentPosition((p) => setPin([+p.coords.latitude.toFixed(6), +p.coords.longitude.toFixed(6)]),
    () => {}, { enableHighAccuracy: true, timeout: 15000 });
  const save = () => {
    const c = pts.length >= 3 ? centroid(pts) : pin;
    if (!c) return;
    setField({ ...field, coords: { lat: +c[0].toFixed(4), lon: +c[1].toFixed(4) }, boundary: pts.length >= 3 ? pts : null,
      area_ha: pts.length >= 3 ? +ha.toFixed(3) : field.area_ha || null, site: null });
    onClose();
  };

  return (
    <div className="panel" style={{ gridColumn: "1 / -1" }}>
      <div className="panel-head"><div><h3>{t("fm_title")}</h3><p>{draw ? t("fm_drawHelp") : t("fm_pinHelp")}</p></div></div>
      <div className="btn-row" style={{ padding: "0 16px" }}>
        <div className="segmented" role="group" aria-label={t("fm_mode")}>
          <button aria-pressed={!draw} onClick={() => setDraw(false)}>{t("fm_pin")}</button>
          <button aria-pressed={draw} onClick={() => setDraw(true)}>{t("fm_draw")}</button>
        </div>
        <button className="btn" onClick={gps}><LocateFixed size={16} />{t("useMyLocation")}</button>
        <button className="btn" onClick={() => setSat(!sat)}><Layers size={16} />{sat ? t("fm_mapView") : t("fm_satView")}</button>
        {draw && <button className="btn" onClick={() => setPts(pts.slice(0, -1))} disabled={!pts.length}><Undo2 size={16} />{t("fm_undo")}</button>}
        {draw && <button className="btn" onClick={() => setPts([])} disabled={!pts.length}><Trash2 size={16} />{t("fm_clear")}</button>}
      </div>
      <div className="map" style={{ height: 360, margin: 16 }}>
        <MapContainer key={home ? "home" : "district"} center={center} zoom={pin || pts.length ? 17 : home ? 14 : 11} style={{ height: "100%", width: "100%" }}>
          {sat
            ? <TileLayer attribution="Imagery &copy; Esri, Maxar, Earthstar Geographics" url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}" maxNativeZoom={18} maxZoom={20} />
            : <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" maxNativeZoom={19} maxZoom={20} />}
          <Clicks onClick={tap} />
          {pts.length >= 3 && <Polygon positions={pts} pathOptions={{ color: "#f5c542", weight: 3, fillOpacity: 0.2 }} />}
          {pts.length > 0 && pts.length < 3 && <Polyline positions={pts} pathOptions={{ color: "#f5c542", weight: 3 }} />}
          {pts.map((p, i) => <CircleMarker key={i} center={p} radius={5} pathOptions={{ color: "#fff", fillColor: "#f5c542", fillOpacity: 1 }} />)}
          {!draw && pin && <CircleMarker center={pin} radius={9} pathOptions={{ color: "#fff", weight: 3, fillColor: "#1f6f8b", fillOpacity: 1 }} />}
        </MapContainer>
      </div>
      <div className="panel-foot btn-row" style={{ justifyContent: "space-between" }}>
        <span>{pts.length >= 3 ? t("fm_area", { ha: ha.toFixed(2), acre: (ha / UNIT_HA.acre).toFixed(2), cent: Math.round(ha / UNIT_HA.cent) }) : draw ? t("fm_needCorners") : ""}</span>
        <span className="btn-row">
          <button className="btn" onClick={onClose}>{t("cancel")}</button>
          <button className="btn btn-primary" onClick={save} disabled={!(pin || pts.length >= 3)}><Check size={16} />{t("fm_save")}</button>
        </span>
      </div>
    </div>
  );
}

/** What the map says about the field. Cached on the field object, so it loads once per field. */
export function useSite(field, setField) {
  const [state, setState] = useState({ data: field.site || null, error: null });
  const key = field.coords ? `${field.coords.lat},${field.coords.lon}` : null;
  useEffect(() => {
    if (!key || field.site) { setState({ data: field.site || null, error: null }); return; }
    let live = true;
    setState({ data: null, error: null });
    getJSON(`/api/farmer/site?lat=${field.coords.lat}&lon=${field.coords.lon}`, { ttl: 30 * 86400000 })
      .then((d) => { if (!live) return; setState({ data: d, error: null }); if (!Object.keys(d.errors || {}).length) setField?.({ ...field, site: d }); })
      .catch((e) => live && setState({ data: null, error: e.message }));
    return () => { live = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}

export function FieldDetails({ field, setField }) {
  const { t } = useLanguage();
  const { data, error } = useSite(field, setField);
  if (!field.coords) return <p className="muted">{t("fd_markFirst")}</p>;
  if (error) return <div className="msg msg-error">{error}</div>;
  if (!data) return <p className="muted">{t("fd_loading")}</p>;
  const { terrain, soil, osm, derived, notes } = data;
  const m = (x) => (x >= 1000 ? `${(x / 1000).toFixed(1)} km` : `${x} m`);
  return (
    <div className="stack">
      <div className="kv">
        {field.area_ha && <><span>{t("fd_area")}</span><span>{t("fm_area", { ha: field.area_ha.toFixed(2), acre: (field.area_ha / UNIT_HA.acre).toFixed(2), cent: Math.round(field.area_ha / UNIT_HA.cent) })}</span></>}
        {soil && <><span>{t("fd_soil")}</span><span>{t(`tex_${soil.texture.replace(/ /g, "_")}`)} ({t("fd_soilParts", { clay: soil.clay_pct, sand: soil.sand_pct })})</span></>}
        {soil?.ph != null && <><span>{t("fd_ph")}</span><span>{soil.ph}{soil.ph < 5.5 ? ` · ${t("fd_acidic")}` : ""}</span></>}
        {soil?.stones_pct != null && <><span>{t("fd_stones")}</span><span>{soil.stones_pct}%{derived.rocky ? ` · ${t("fd_rocky")}` : ""}</span></>}
        {terrain && <><span>{t("fd_height")}</span><span>{t("fd_heightVal", { m: terrain.elevation_m, slope: terrain.slope_pct })}{terrain.relative_height_m <= -2 ? ` · ${t("fd_low")}` : ""}</span></>}
        {derived?.drainage && <><span>{t("fd_drainage")}</span><span>{t(`drain_${derived.drainage}`)}</span></>}
        {derived?.flood_exposure === "higher" && <><span>{t("fd_flood")}</span><span><strong>{t("fd_floodHigher")}</strong></span></>}
      </div>
      {osm && (
        <div><h3>{t("fd_water")}</h3>
          {osm.water.length ? <ul className="plain-list">{osm.water.slice(0, 5).map((w) => <li key={w.kind}>{t(`water_${w.kind}`)}{w.name ? ` (${w.name})` : ""}: {m(w.distance_m)}</li>)}</ul>
            : <p className="muted">{t("fd_noWater")}</p>}
        </div>
      )}
      {notes?.length > 0 && <div><h3>{t("fd_whatItMeans")}</h3><ul className="plain-list">{notes.map((n) => <li key={n.id}>{t(`fdn_${n.id}`, { ph: soil?.ph, stones: soil?.stones_pct, slope: terrain?.slope_pct?.toFixed?.(0) })}</li>)}</ul></div>}
      <p className="muted">{t("fd_sources")}</p>
      {Object.keys(data.errors || {}).length > 0 && <p className="muted">{t("fd_partial")}</p>}
    </div>
  );
}
