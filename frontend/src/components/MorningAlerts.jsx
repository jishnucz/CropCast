/** Morning alerts by Web Push (backend/push.py): a notification only when there is something to act on.
 * Needs the installed app (a service worker, https); in local development it says so instead of failing. */
import { useEffect, useState } from "react";
import { Bell, BellOff } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { getJSON } from "../api";
import { API } from "../config";

const toBytes = (b64) => {
  const s = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(s, (ch) => ch.charCodeAt(0));
};
const fieldBody = (f) => ({ location: f.location, ...(f.coords ? { lat: f.coords.lat, lon: f.coords.lon } : {}), crop: f.crop || "rice",
  season: f.season || null, sowing_date: f.sowing || null, variety_days: f.variety ? Number(f.variety) : null, stage: f.stage || null });
const stored = () => { try { return localStorage.getItem("cc_push") === "1"; } catch { return false; } };

export default function MorningAlerts({ field }) {
  const { t, language } = useLanguage();
  const [state, setState] = useState(stored() ? "on" : "off");
  const supported = typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

  const send = async (sub) => {
    const r = await fetch(`${API}/api/push/subscribe`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subscription: sub.toJSON(), field: fieldBody(field), lang: language }) });
    if (!r.ok) throw new Error(String(r.status));
  };
  // the subscription follows the field and language: re-send when they change
  useEffect(() => {
    if (state !== "on" || !supported) return;
    navigator.serviceWorker.getRegistration().then((reg) => reg?.pushManager.getSubscription()).then((sub) => sub && send(sub)).catch(() => {});
  }, [field.location, field.coords, field.crop, field.season, field.sowing, field.variety, field.stage, language]); // eslint-disable-line react-hooks/exhaustive-deps

  const on = async () => {
    try {
      if ((await Notification.requestPermission()) !== "granted") return setState("denied");
      const reg = await navigator.serviceWorker.getRegistration();
      if (!reg) return setState("unavailable");
      const { key } = await getJSON("/api/push/key");
      const sub = (await reg.pushManager.getSubscription()) || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toBytes(key) }));
      await send(sub);
      try { localStorage.setItem("cc_push", "1"); } catch { /* remembered for this visit only */ }
      setState("on");
    } catch {
      setState("error");
    }
  };
  const off = async () => {
    try {
      const sub = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription();
      if (sub) {
        await fetch(`${API}/api/push/unsubscribe`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(sub.toJSON()) });
        await sub.unsubscribe();
      }
    } catch { /* already gone */ }
    try { localStorage.removeItem("cc_push"); } catch { /* nothing stored */ }
    setState("off");
  };

  if (!supported) return <span className="muted">{t("al_unsupported")}</span>;
  return (
    <span className="tp-alerts">
      {state === "on"
        ? <><span className="muted">{t("al_onNote")}</span><button className="btn" onClick={off}><BellOff size={16} />{t("al_off")}</button></>
        : <button className="btn" onClick={on}><Bell size={16} />{t("al_on")}</button>}
      {["denied", "unavailable", "error"].includes(state) && <span className="muted">{t(`al_${state}`)}</span>}
    </span>
  );
}
