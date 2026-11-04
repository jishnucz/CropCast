/** Logged-in app: navigation rail, the field bar (crop, location, season, sowing date, variety) and the pages.
 * The forecast is fetched once here and shared, so every page shows the same numbers. */
import { useEffect, useState } from "react";
import { House, CalendarDays, Map, MessageSquare, ScanLine, ClipboardList, BarChart3, LifeBuoy, User, LogOut, LocateFixed, X, Languages, Pencil, MapPin } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { LANGS } from "../i18n";
import { useToast } from "../components/Toast";
import Logo from "../components/Logo";
import Profile from "../components/Profile";
import SmartAdvisor from "../components/SmartAdvisor";
import CropDiseaseDetector from "../components/CropDiseaseDetector";
import OfflineSettings from "../components/OfflineSettings";
import OfflineIndicator from "../components/OfflineIndicator";
import AnalysisResearch from "../components/AnalysisResearch";
import PredictiveAdvisory from "../components/PredictiveAdvisory";
import DistrictMap from "../components/DistrictMap";
import FarmPlanner from "../components/FarmPlanner";
import FieldMap, { UNIT_HA } from "../components/FieldMap";
import ErrorBoundary from "../components/ErrorBoundary";
import Home from "./Home";
import { getJSON } from "../api";

const NAV = [
  ["navForecast", [["home", House], ["week", CalendarDays], ["map", Map]]],
  ["navAssist", [["advisor", MessageSquare], ["leaf", ScanLine]]],
  ["navPlan", [["planner", ClipboardList]]],
  ["navAbout", [["accuracy", BarChart3], ["help", LifeBuoy]]],
];
const DEFAULT_FIELD = { location: "Palakkad", season: "Mundakan", sowing: "", coords: null, crop: "rice", variety: "", stage: "",
  boundary: null, area_ha: null, irrigation: "", site: null };
const IRRIGATION = ["canal", "well", "borewell", "pond", "river", "rainfed"];
const RICE_STAGES = ["Germination", "Vegetative", "Panicle", "Flowering", "GrainFilling", "Maturity"];
const CROPS = ["rice", "coconut", "banana", "tapioca", "vegetables"];
const CACHE_KEY = "cc_last_forecast";

const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage full or blocked */ } };

/** Shared forecast for the current field; falls back to the last saved copy when offline. */
function useForecast(field) {
  const [state, setState] = useState({ data: null, error: null, loading: true, savedAt: null });
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    const q = new URLSearchParams({ season: field.season, crop: field.crop, ...(field.sowing ? { sowing_date: field.sowing } : {}),
      ...(field.crop === "rice" && field.variety ? { variety_days: field.variety } : {}),
      ...(field.crop === "rice" && field.stage ? { stage: field.stage } : {}),
      ...(field.coords ? { lat: field.coords.lat, lon: field.coords.lon } : {}) });
    const url = field.coords ? `/api/forecast/point?${q}` : `/api/forecast/${encodeURIComponent(field.location)}?${q}`;
    getJSON(url)
      .then((data) => { if (!live) return; save(CACHE_KEY, { data, field, savedAt: new Date().toISOString() }); setState({ data, error: null, loading: false, savedAt: null }); })
      .catch((e) => {
        if (!live) return;
        const c = load(CACHE_KEY, null);
        const same = c && c.field.location === field.location && c.field.season === field.season && c.field.crop === field.crop && !!c.field.coords === !!field.coords;
        setState({ data: same ? c.data : null, error: e.message, loading: false, savedAt: same ? c.savedAt : null });
      });
    return () => { live = false; };
  }, [field.location, field.season, field.sowing, field.coords, field.crop, field.variety]);
  return state;
}

function FieldBar({ field, setField, locations, t, locale, editing, setEditing }) {
  const { place } = useLanguage();
  const toast = useToast();
  const [mapOpen, setMapOpen] = useState(false);
  const [unit, setUnit] = useState("acre");
  // Coimbatore side: Tamil Nadu season names (TNAU) for the same sowing windows
  const tn = field.location === "Coimbatore" || field.site?.region === "TN";
  const seasonName = (s) => t(`${tn ? "tn_" : ""}${s.toLowerCase()}`);
  const locate = () => {
    if (!navigator.geolocation) return toast.error("This browser cannot share its location.");
    navigator.geolocation.getCurrentPosition(
      (p) => setField({ ...field, coords: { lat: +p.coords.latitude.toFixed(4), lon: +p.coords.longitude.toFixed(4) }, site: null }),
      (e) => toast.error(`Location not shared: ${e.message}`),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  };
  if (!editing) {
    const sown = field.sowing && new Date(field.sowing + "T00:00:00").toLocaleDateString(locale, { day: "numeric", month: "short" });
    return (
      <div className="fieldbar">
        <span>
          <strong>{t(`crop_${field.crop}`)}</strong>{", "}
          {field.coords ? t("yourField") : place(field.location)}
          {field.crop === "rice" && `, ${seasonName(field.season)}, ${field.stage ? t(field.stage) : sown ? t("sownOn", { date: sown }) : t("usualSowing")}`}
          {field.crop === "rice" && field.variety && `, ${field.variety} ${t("daysShort")}`}
          {field.area_ha ? `, ${(field.area_ha / UNIT_HA.acre).toFixed(2)} ${t("unit_acre")}` : ""}
        </span>
        <button className="btn" onClick={() => setEditing(true)}><Pencil size={16} />{t("change")}</button>
      </div>
    );
  }
  return (
    <>
      <label className="field">{t("crop")}
        <select className="control" value={field.crop} onChange={(e) => setField({ ...field, crop: e.target.value })}>
          {CROPS.map((c) => <option key={c} value={c}>{t(`crop_${c}`)}</option>)}
        </select>
      </label>
      <label className="field">{t("location")}
        <select className="control" value={field.location} onChange={(e) => setField({ ...field, location: e.target.value, coords: null })}>
          {(locations.length ? locations : [field.location]).map((l) => <option key={l} value={l}>{place(l)}</option>)}
        </select>
      </label>
      <div className="field">{t("myField")}
        {field.coords ? (
          <span className="control-row">
            <button className="control" style={{ display: "flex", alignItems: "center", textAlign: "left" }} onClick={() => setMapOpen(true)}>
              {field.boundary ? t("fm_marked") : `${field.coords.lat}, ${field.coords.lon}`}</button>
            <button className="btn btn-icon" onClick={() => setField({ ...field, coords: null, boundary: null, site: null })} aria-label={t("clearLocation")}><X size={16} /></button>
          </span>
        ) : (
          <span className="control-row">
            <button className="btn btn-trunc" onClick={() => setMapOpen(true)}><MapPin size={16} /><span>{t("fm_mark")}</span></button>
            <button className="btn btn-icon" onClick={locate} title={t("useMyLocation")} aria-label={t("useMyLocation")}><LocateFixed size={16} /></button>
          </span>
        )}
      </div>
      <label className="field">{t("fd_area")}
        <span className="control-row">
          <input className="control" type="number" min="0" step="0.01" disabled={!!field.boundary}
            value={field.area_ha ? +(field.area_ha / UNIT_HA[unit]).toFixed(unit === "cent" ? 0 : 2) : ""}
            onChange={(e) => setField({ ...field, area_ha: e.target.value === "" ? null : +e.target.value * UNIT_HA[unit] })} />
          <select className="control" value={unit} onChange={(e) => setUnit(e.target.value)} aria-label={t("pl_unit")}>
            {Object.keys(UNIT_HA).map((u) => <option key={u} value={u}>{t(`unit_${u}`)}</option>)}
          </select>
        </span>
      </label>
      <label className="field">{t("fd_irrigation")}
        <select className="control" value={field.irrigation || ""} onChange={(e) => setField({ ...field, irrigation: e.target.value })}>
          <option value="">{t("fd_notSaid")}</option>
          {IRRIGATION.map((k) => <option key={k} value={k}>{t(`irr_${k}`)}</option>)}
        </select>
      </label>
      {mapOpen && <FieldMap field={field} setField={setField} onClose={() => setMapOpen(false)} />}
      <label className="field">{t("season")}
        <select className="control" value={field.season} onChange={(e) => setField({ ...field, season: e.target.value })}>
          <option value="Virippu">{seasonName("Virippu")}</option>
          <option value="Mundakan">{seasonName("Mundakan")}</option>
          <option value="Puncha">{seasonName("Puncha")}</option>
        </select>
      </label>
      <label className="field">{t("sowingDate")}
        <input className="control" type="date" value={field.sowing} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setField({ ...field, sowing: e.target.value })} />
      </label>
      {field.crop === "rice" && (
        <label className="field" title={t("varietyHint")}>{t("varietyDays")}
          <input className="control" type="number" min="90" max="160" step="5" placeholder="110" value={field.variety}
            onChange={(e) => setField({ ...field, variety: e.target.value })}
            onBlur={(e) => { const v = Number(e.target.value); if (e.target.value && !(v >= 90 && v <= 160)) setField({ ...field, variety: "" }); }} />
        </label>
      )}
      {field.crop === "rice" && (
        <label className="field" title={t("stageSeenHint")}>{t("stageSeen")}
          <select className="control" value={field.stage || ""} onChange={(e) => setField({ ...field, stage: e.target.value })}>
            <option value="">{t("stageAuto")}</option>
            {RICE_STAGES.map((s) => <option key={s} value={s}>{t(s)}</option>)}
          </select>
        </label>
      )}
      <div className="field"><span aria-hidden="true">&nbsp;</span><button className="btn btn-primary" onClick={() => setEditing(false)}>{t("done")}</button></div>
    </>
  );
}

export default function Dashboard({ user, onLogout }) {
  const { language, setLanguage, t, locale } = useLanguage();
  const toast = useToast();
  const [page, setPage] = useState(() => load("cc_page", "home"));
  const [editing, setEditing] = useState(false);
  const [plannerTab, setPlannerTab] = useState(null);
  const [field, setFieldState] = useState(() => ({ ...DEFAULT_FIELD, ...load("cc_field", {}) }));
  const [locations, setLocations] = useState([]);
  const [showProfile, setShowProfile] = useState(false);
  const [profile, setProfile] = useState(() => load("cc_profile", null));
  const forecast = useForecast(field);

  useEffect(() => { getJSON("/api/locations", { ttl: 3600000 }).then(setLocations).catch(() => setLocations([])); }, []);

  const setField = (f) => { setFieldState(f); save("cc_field", f); };
  const go = (p, tab = null) => { setPage(p); setPlannerTab(tab); save("cc_page", p); window.scrollTo(0, 0); };
  const editField = () => { setEditing(true); window.scrollTo(0, 0); };
  const saveProfile = (p) => { setProfile(p); save("cc_profile", p); setShowProfile(false); toast.success("Profile saved"); };
  const usesField = ["home", "week", "map", "advisor", "planner"].includes(page);

  return (
    <div className="shell">
      <nav className="rail" aria-label="Main">
        <div className="brand"><Logo size={28} tile="#22323f" />{t("appName")}</div>
        {NAV.map(([group, items]) => (
          <div className="nav-group" key={group}>
            <div className="nav-label">{t(group)}</div>
            {items.map(([id, Icon]) => (
              <button key={id} className="nav-btn" aria-current={page === id ? "page" : undefined} onClick={() => go(id)}>
                <Icon size={18} aria-hidden="true" />{t(id)}
              </button>
            ))}
          </div>
        ))}
        <div className="rail-foot">
          <label className="rail-lang"><Languages size={16} aria-hidden="true" /><span className="sr-only">{t("language")}</span>
            <select value={language} onChange={(e) => setLanguage(e.target.value)}>
              {LANGS.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
            </select>
          </label>
          <button className="nav-btn" onClick={() => setShowProfile(true)}><User size={18} aria-hidden="true" />{profile?.name || user?.name || t("profile")}</button>
          <button className="nav-btn" onClick={onLogout}><LogOut size={18} aria-hidden="true" />{t("signOut")}</button>
        </div>
      </nav>

      <div className="main">
        <div className={`topbar ${usesField ? "" : "topbar-slim"}`}>
          {usesField && <FieldBar field={field} setField={setField} locations={locations} t={t} locale={locale} editing={editing} setEditing={setEditing} />}
          <div className="topbar-end lang-mobile">
            <label className="field">{t("language")}
              <select className="control" value={language} onChange={(e) => setLanguage(e.target.value)}>
                {LANGS.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
              </select>
            </label>
          </div>
        </div>

        <main className="content">
          <ErrorBoundary key={page}>
            {page === "home" && <Home field={field} forecast={forecast} go={go} onEditField={editField} />}
            {page === "week" && <PredictiveAdvisory field={field} forecast={forecast} />}
            {page === "map" && <DistrictMap season={field.season} onPick={(location) => { setField({ ...field, location, coords: null }); go("week"); }} />}
            {page === "advisor" && <SmartAdvisor field={field} forecast={forecast} />}
            {page === "leaf" && <CropDiseaseDetector />}
            {page === "planner" && <FarmPlanner key={plannerTab || "planner"} field={field} setField={setField} forecast={forecast} profile={profile} initialTab={plannerTab} />}
            {page === "accuracy" && <AnalysisResearch />}
            {page === "help" && <OfflineSettings forecast={forecast} />}
          </ErrorBoundary>
        </main>
      </div>

      {showProfile && (
        <div className="modal-backdrop" onClick={() => setShowProfile(false)}>
          <div className="modal" role="dialog" aria-modal="true" aria-label={t("profile")} onClick={(e) => e.stopPropagation()}>
            <Profile user={user} profile={profile} locations={locations} onSave={saveProfile} onClose={() => setShowProfile(false)} />
          </div>
        </div>
      )}
      <OfflineIndicator />
    </div>
  );
}
