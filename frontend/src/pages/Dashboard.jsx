/** Logged-in app: navigation rail, the field bar (location, season, sowing date) and the pages.
 * The forecast is fetched once here and shared, so every page shows the same numbers. */
import { useEffect, useState } from "react";
import { CalendarDays, Map, MessageSquare, ScanLine, ClipboardList, BarChart3, LifeBuoy, User, LogOut, LocateFixed, X, Languages } from "lucide-react";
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
import ErrorBoundary from "../components/ErrorBoundary";
import { getJSON } from "../api";

const NAV = [
  ["navForecast", [["week", CalendarDays], ["map", Map]]],
  ["navAssist", [["advisor", MessageSquare], ["leaf", ScanLine]]],
  ["navPlan", [["planner", ClipboardList]]],
  ["navAbout", [["accuracy", BarChart3], ["help", LifeBuoy]]],
];
const DEFAULT_FIELD = { location: "Palakkad", season: "Mundakan", sowing: "", coords: null };
const CACHE_KEY = "cc_last_forecast";

const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage full or blocked */ } };

/** Shared forecast for the current field; falls back to the last saved copy when offline. */
function useForecast(field) {
  const [state, setState] = useState({ data: null, error: null, loading: true, savedAt: null });
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    const q = new URLSearchParams({ season: field.season, ...(field.sowing ? { sowing_date: field.sowing } : {}),
      ...(field.coords ? { lat: field.coords.lat, lon: field.coords.lon } : {}) });
    const url = field.coords ? `/api/forecast/point?${q}` : `/api/forecast/${encodeURIComponent(field.location)}?${q}`;
    getJSON(url)
      .then((data) => { if (!live) return; save(CACHE_KEY, { data, field, savedAt: new Date().toISOString() }); setState({ data, error: null, loading: false, savedAt: null }); })
      .catch((e) => {
        if (!live) return;
        const c = load(CACHE_KEY, null);
        const same = c && c.field.location === field.location && c.field.season === field.season && !!c.field.coords === !!field.coords;
        setState({ data: same ? c.data : null, error: e.message, loading: false, savedAt: same ? c.savedAt : null });
      });
    return () => { live = false; };
  }, [field.location, field.season, field.sowing, field.coords]);
  return state;
}

function FieldBar({ field, setField, locations, t }) {
  const toast = useToast();
  const locate = () => {
    if (!navigator.geolocation) return toast.error("This browser cannot share its location.");
    navigator.geolocation.getCurrentPosition(
      (p) => setField({ ...field, coords: { lat: +p.coords.latitude.toFixed(4), lon: +p.coords.longitude.toFixed(4) } }),
      (e) => toast.error(`Location not shared: ${e.message}`),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  };
  return (
    <>
      <label className="field">{t("location")}
        <select className="control" value={field.location} onChange={(e) => setField({ ...field, location: e.target.value, coords: null })}>
          {(locations.length ? locations : [field.location]).map((l) => <option key={l}>{l}</option>)}
        </select>
      </label>
      <div className="field">{t("myField")}
        {field.coords ? (
          <span className="control-row">
            <span className="control" style={{ display: "flex", alignItems: "center" }}>{field.coords.lat}, {field.coords.lon}</span>
            <button className="btn btn-icon" onClick={() => setField({ ...field, coords: null })} aria-label={t("clearLocation")}><X size={16} /></button>
          </span>
        ) : <button className="btn btn-trunc" onClick={locate} title={t("useMyLocation")}><LocateFixed size={16} /><span>{t("useMyLocation")}</span></button>}
      </div>
      <label className="field">{t("season")}
        <select className="control" value={field.season} onChange={(e) => setField({ ...field, season: e.target.value })}>
          <option value="Virippu">{t("virippu")}</option>
          <option value="Mundakan">{t("mundakan")}</option>
        </select>
      </label>
      <label className="field">{t("sowingDate")}
        <input className="control" type="date" value={field.sowing} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setField({ ...field, sowing: e.target.value })} />
      </label>
    </>
  );
}

export default function Dashboard({ user, onLogout }) {
  const { language, setLanguage, t } = useLanguage();
  const toast = useToast();
  const [page, setPage] = useState(() => load("cc_page", "week"));
  const [field, setFieldState] = useState(() => ({ ...DEFAULT_FIELD, ...load("cc_field", {}) }));
  const [locations, setLocations] = useState([]);
  const [showProfile, setShowProfile] = useState(false);
  const [profile, setProfile] = useState(() => load("cc_profile", null));
  const forecast = useForecast(field);

  useEffect(() => { getJSON("/api/locations", { ttl: 3600000 }).then(setLocations).catch(() => setLocations([])); }, []);

  const setField = (f) => { setFieldState(f); save("cc_field", f); };
  const go = (p) => { setPage(p); save("cc_page", p); window.scrollTo(0, 0); };
  const saveProfile = (p) => { setProfile(p); save("cc_profile", p); setShowProfile(false); toast.success("Profile saved"); };
  const usesField = ["week", "map", "advisor", "planner"].includes(page);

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
          {usesField && <FieldBar field={field} setField={setField} locations={locations} t={t} />}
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
            {page === "week" && <PredictiveAdvisory field={field} forecast={forecast} />}
            {page === "map" && <DistrictMap season={field.season} onPick={(location) => { setField({ ...field, location, coords: null }); go("week"); }} />}
            {page === "advisor" && <SmartAdvisor field={field} forecast={forecast} />}
            {page === "leaf" && <CropDiseaseDetector />}
            {page === "planner" && <FarmPlanner field={field} forecast={forecast} profile={profile} onEditField={() => window.scrollTo(0, 0)} />}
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
