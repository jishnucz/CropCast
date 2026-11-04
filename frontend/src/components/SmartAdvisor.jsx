/** Ask the advisor: typed or spoken questions, plus leaf photos, answered with live forecast data and cited sources.
 * Data: POST /api/ai-agent/query (context: location, crop, stage) and POST /classify-crop for photos. */
import { Fragment, useEffect, useRef, useState } from "react";
import { Send, Mic, Square, ImagePlus, RotateCcw, Volume2 } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { API } from "../config";
import { leafVerdict } from "./CropDiseaseDetector";
import { speak } from "../utils/forecastText";

/** **bold** and line breaks only; the agent returns light markdown. */
function Rich({ text }) {
  return text.split("\n").map((line, i) => (
    <Fragment key={i}>
      {line.split(/(\*\*[^*]+\*\*)/g).map((part, j) => (part.startsWith("**") ? <strong key={j}>{part.slice(2, -2)}</strong> : part))}
      {"\n"}
    </Fragment>
  ));
}

// starter questions per crop; the backend answers them from data/rice_practices.csv and data/crop_practices.csv
const CROP_QUESTIONS = {
  coconut: ["What pests attack coconut?", "How do I control rhinoceros beetle?", "When should I apply fertiliser to coconut?"],
  banana: ["What diseases affect banana?", "My banana leaves have yellow streaks", "How do I protect banana from wind?"],
  tapioca: ["What diseases affect tapioca?", "Tapioca leaves are yellow and curled", "When should I plant tapioca?"],
  vegetables: ["My brinjal shoots are wilting", "My okra leaves have yellow veins", "How do I grow vegetables in the rain?"],
};

function suggestionsFor(field, stage, t, place) {
  const crop = field.crop || "rice", where = place(field.location);
  const base = [t("q_water", { crop: t(`crop_${crop}`).toLowerCase(), place: where }), t("q_spray"), t("q_rain", { place: where })];
  if (crop !== "rice") return [...base, ...(CROP_QUESTIONS[crop] || [])].slice(0, 5);
  return [...base, stage ? t("q_stage", { stage: t(stage).toLowerCase() }) : t("q_heat"), t("q_bph")];
}

export default function SmartAdvisor({ field, forecast }) {
  const { speechLang, t, place, language } = useLanguage();
  const stage = forecast?.data?.days?.[0]?.rice_stage || null;
  // the conversation is kept on this device so it survives page changes and reloads (photos are not kept)
  const [log, setLog] = useState(() => { try { return JSON.parse(localStorage.getItem("cc_chat")) || []; } catch { return []; } });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const recog = useRef(null);
  const fileRef = useRef(null);
  const endRef = useRef(null);
  const speechOK = typeof window !== "undefined" && !!(window.SpeechRecognition || window.webkitSpeechRecognition);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [log, busy]);
  useEffect(() => {
    try { localStorage.setItem("cc_chat", JSON.stringify(log.slice(-40).map(({ image, ...m }) => m))); } catch { /* storage full; keep in memory */ }
  }, [log]);
  useEffect(() => () => recog.current?.abort(), []);

  const ask = async (q) => {
    const question = (q ?? text).trim();
    if (!question || busy) return;
    setText("");
    setLog((l) => [...l, { who: "user", text: question }]);
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/ai-agent/query`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: question, context: { location: field.location, crop: field.crop || "rice", season: field.season, ...(field.sowing ? { sowing_date: field.sowing } : {}),
          ...((field.crop || "rice") === "rice" && stage ? { stage } : {}), ...((field.crop || "rice") === "rice" && field.stage ? { stage_seen: field.stage } : {}), ...((field.crop || "rice") === "rice" && field.variety ? { variety_days: Number(field.variety) } : {}),
          lang: language, history: log.filter((m) => m.who === "user" && !m.image).slice(-6).map((m) => m.text) } }),
      });
      const d = await res.json();
      setLog((l) => [...l, { who: "bot", text: d.answer || d.error || t("adv_noAnswer"), sources: d.citations || [], recs: d.recommendations || [], follow: d.follow_up_questions || [], failed: !d.success, ai: d.agent_type === "ai" ? d.model : null, aiNote: d.ai_note || null }]);
    } catch {
      setLog((l) => [...l, { who: "bot", text: t("adv_unreachable"), failed: true }]);
    } finally {
      setBusy(false);
    }
  };

  const listen = () => {
    if (listening) { recog.current?.stop(); return; }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    const r = new SR();
    r.lang = speechLang; r.interimResults = true; r.continuous = false;
    r.onresult = (e) => setText(Array.from(e.results).map((x) => x[0].transcript).join(" "));
    r.onerror = () => setListening(false);
    r.onend = () => setListening(false);
    recog.current = r; r.start(); setListening(true);
  };

  const sendPhoto = async (file) => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setLog((l) => [...l, { who: "user", text: t("adv_photoSent"), image: url }]);
    setBusy(true);
    try {
      const form = new FormData(); form.append("file", file);
      const d = await (await fetch(`${API}/classify-crop`, { method: "POST", body: form })).json();
      if (!d.success) throw new Error(t("lc_failed"));
      const dz = d.disease;
      const lines = [];
      if (dz) { const v = leafVerdict(dz, t); lines.push(v.text); if (v.action) lines.push(v.action); }
      if (dz?.advice && language === "en") lines.push(`**${dz.advice.title}**: ${dz.advice.text}`);
      const recs = [];
      setLog((l) => [...l, { who: "bot", text: lines.join("\n"), recs, sources: dz ? [{ source: `Leaf disease model ${dz.model}` }] : [] }]);
    } catch (e) {
      setLog((l) => [...l, { who: "bot", text: e.message, failed: true }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("advisor")}</h1>
          <p>{t("adv_intro", { crop: t(`crop_${field.crop || "rice"}`).toLowerCase(), place: place(field.location) })}{(field.crop || "rice") === "rice" && stage ? ` ${t("adv_stage", { stage: t(stage).toLowerCase() })}` : ""}</p>
        </div>
        {log.length > 0 && <button className="btn" onClick={() => setLog([])}><RotateCcw size={16} />{t("adv_new")}</button>}
      </div>

      <div className="panel chat">
        <div className="chat-log" aria-live="polite">
          {log.length === 0 && (
            <div className="stack" style={{ gap: 10 }}>
              <p className="muted">{t("adv_try")}</p>
              <div className="suggestions">{suggestionsFor(field, stage, t, place).map((s) => <button key={s} className="chip" onClick={() => ask(s)}>{s}</button>)}</div>
            </div>
          )}
          {log.map((m, i) => (
            <div key={i} className={`bubble ${m.who === "user" ? "bubble-user" : "bubble-bot"}`}>
              {m.image && <img src={m.image} alt="Uploaded crop" />}
              <Rich text={m.text} />
              {m.recs?.filter((r) => !m.text.includes(r)).length > 0 && <ul>{m.recs.filter((r) => !m.text.includes(r)).map((r) => <li key={r}>{r}</li>)}</ul>}
              {m.who === "bot" && !m.failed && (
                <div className="meta">
                  {m.ai && <span className="tag">{t("adv_ai")}</span>}
                  {!m.ai && m.aiNote && m.aiNote !== "no_key" && <span className="muted">{t(`adv_note_${m.aiNote}`)}</span>}
                  {m.sources?.length > 0 && <span>{t("adv_sources")}: {[...new Set(m.sources.map((c) => c.source))].join("; ")}</span>}
                  <button type="button" className="btn btn-quiet" onClick={() => speak(m.text.replace(/\*\*/g, ""), speechLang)}><Volume2 size={14} />{t("listen")}</button>
                  {m.follow?.length > 0 && i === log.length - 1 && (
                    <div className="suggestions">{m.follow.map((f) => <button key={f} className="chip" onClick={() => ask(f)}>{f}</button>)}</div>
                  )}
                </div>
              )}
            </div>
          ))}
          {busy && <div className="bubble bubble-bot muted">{t("adv_busy")}</div>}
          <div ref={endRef} />
        </div>

        <form className="chat-input" onSubmit={(e) => { e.preventDefault(); ask(); }}>
          <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={(e) => { sendPhoto(e.target.files?.[0]); e.target.value = ""; }} />
          <button type="button" className="btn btn-icon" onClick={() => fileRef.current?.click()} aria-label={t("adv_photo")} disabled={busy}><ImagePlus size={18} /></button>
          {speechOK && (
            <button type="button" className={`btn btn-icon ${listening ? "recording" : ""}`} onClick={listen} aria-label={listening ? t("adv_stop") : t("adv_speak")} aria-pressed={listening}>
              {listening ? <Square size={16} /> : <Mic size={18} />}
            </button>
          )}
          <label className="sr-only" htmlFor="ask">{t("adv_question")}</label>
          <textarea id="ask" className="control" rows={1} value={text} placeholder={listening ? t("adv_listening") : t("adv_placeholder")}
            onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } }} />
          <button className="btn btn-primary" disabled={busy || !text.trim()}><Send size={16} />{t("adv_ask")}</button>
        </form>
      </div>
      {!speechOK && <p className="muted">{t("adv_noVoice")}</p>}
    </>
  );
}
