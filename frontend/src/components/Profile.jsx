/** Profile: name, village, farm size and crops. Farm size feeds the input planner. */
import { useState } from "react";
import { useLanguage } from "../LanguageContext";
import { X } from "lucide-react";

const CROPS = ["Rice", "Coconut", "Banana", "Vegetables", "Arecanut"];

export default function Profile({ user, profile, locations = [], onSave, onClose }) {
  const { place } = useLanguage();
  const [f, setF] = useState({ name: profile?.name || user?.name || "", phone: profile?.phone || "", location: profile?.location || "", landSize: profile?.landSize || "", crops: profile?.crops || ["Rice"] });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const toggle = (c) => setF({ ...f, crops: f.crops.includes(c) ? f.crops.filter((x) => x !== c) : [...f.crops, c] });
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSave?.({ ...f, landSize: f.landSize === "" ? "" : +f.landSize }); }}>
      <div className="panel-head"><h2>Profile</h2><button type="button" className="btn btn-icon btn-quiet" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
      <div className="panel-body stack">
        <label className="field">Name<input className="control" value={f.name} onChange={set("name")} autoComplete="name" /></label>
        <label className="field">Phone<input className="control" type="tel" value={f.phone} onChange={set("phone")} autoComplete="tel" /></label>
        <label className="field">Nearest forecast location
          <select className="control" value={f.location} onChange={set("location")}><option value="">Choose</option>{locations.map((l) => <option key={l} value={l}>{place(l)}</option>)}</select>
        </label>
        <label className="field">Farm size (hectares)<input className="control" type="number" min="0" step="0.1" value={f.landSize} onChange={set("landSize")} /></label>
        <div className="field">Crops grown
          <div className="segmented" role="group" aria-label="Crops grown">{CROPS.map((c) => <button type="button" key={c} aria-pressed={f.crops.includes(c)} onClick={() => toggle(c)}>{c}</button>)}</div>
        </div>
        <p className="muted">Stored on this device only.</p>
      </div>
      <div className="panel-foot btn-row" style={{ justifyContent: "flex-end" }}>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary">Save profile</button>
      </div>
    </form>
  );
}
