/** Ask the advisor: typed or spoken questions, plus leaf photos, answered with live forecast data and cited sources.
 * Data: POST /api/ai-agent/query (context: location, crop, stage) and POST /classify-crop for photos. */
import { Fragment, useEffect, useRef, useState } from "react";
import { Send, Mic, Square, ImagePlus, RotateCcw } from "lucide-react";
import { useLanguage } from "../LanguageContext";
import { API } from "../config";

/** **bold** and line breaks only; the agent returns light markdown. */
function Rich({ text }) {
  return text.split("\n").map((line, i) => (
    <Fragment key={i}>
      {line.split(/(\*\*[^*]+\*\*)/g).map((part, j) => (part.startsWith("**") ? <strong key={j}>{part.slice(2, -2)}</strong> : part))}
      {"\n"}
    </Fragment>
  ));
}

function suggestionsFor(field, stage) {
  const place = field.location;
  return [
    `Should I irrigate my rice in ${place} this week?`,
    `What is the weather forecast for ${place}?`,
    stage ? `My rice is at the ${stage.replace("GrainFilling", "grain filling").toLowerCase()} stage. What should I watch for?` : "Which rice stage is most sensitive to heat?",
    "How do I control brown plant hopper?",
  ];
}

export default function SmartAdvisor({ field, forecast }) {
  const { speechLang } = useLanguage();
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
        body: JSON.stringify({ query: question, context: { location: field.location, crop: "rice", season: field.season, ...(field.sowing ? { sowing_date: field.sowing } : {}), ...(stage ? { stage } : {}),
          history: log.filter((m) => m.who === "user" && !m.image).slice(-6).map((m) => m.text) } }),
      });
      const d = await res.json();
      setLog((l) => [...l, { who: "bot", text: d.answer || d.error || "No answer was returned.", sources: d.citations || [], recs: d.recommendations || [], follow: d.follow_up_questions || [], failed: !d.success }]);
    } catch {
      setLog((l) => [...l, { who: "bot", text: "The advisor could not be reached. Check that the server is running, then ask again.", failed: true }]);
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
    setLog((l) => [...l, { who: "user", text: "Photo of my crop", image: url }]);
    setBusy(true);
    try {
      const form = new FormData(); form.append("file", file);
      const d = await (await fetch(`${API}/classify-crop`, { method: "POST", body: form })).json();
      if (!d.success) throw new Error(d.error || "The photo could not be analysed.");
      const dz = d.disease;
      const lines = [];
      if (dz?.verdict) lines.push(`**${dz.verdict}.** Take a closer photo of a single leaf in daylight.`);
      else if (dz) lines.push(`**${dz.is_healthy ? "No disease detected" : dz.disease}** on ${dz.crop.toLowerCase()} (model probability ${dz.confidence}%).`);
      else lines.push("The disease model is not loaded, so only a description is available.");
      if (d.caption) lines.push(`Photo shows: ${d.caption}.`);
      const recs = [...(d.disease_recommendations || []), ...(d.recommendations || [])].slice(0, 5);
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
          <h1>Ask the advisor</h1>
          <p>Answers use today's forecast and current conditions for {field.location}{stage ? `, with your crop at the ${stage === "GrainFilling" ? "grain filling" : stage.toLowerCase()} stage` : ""}. Type, speak or attach a leaf photo.</p>
        </div>
        {log.length > 0 && <button className="btn" onClick={() => setLog([])}><RotateCcw size={16} />New conversation</button>}
      </div>

      <div className="panel chat">
        <div className="chat-log" aria-live="polite">
          {log.length === 0 && (
            <div className="stack" style={{ gap: 10 }}>
              <p className="muted">Try one of these:</p>
              <div className="suggestions">{suggestionsFor(field, stage).map((s) => <button key={s} className="chip" onClick={() => ask(s)}>{s}</button>)}</div>
            </div>
          )}
          {log.map((m, i) => (
            <div key={i} className={`bubble ${m.who === "user" ? "bubble-user" : "bubble-bot"}`}>
              {m.image && <img src={m.image} alt="Uploaded crop" />}
              <Rich text={m.text} />
              {m.recs?.filter((r) => !m.text.includes(r)).length > 0 && <ul>{m.recs.filter((r) => !m.text.includes(r)).map((r) => <li key={r}>{r}</li>)}</ul>}
              {m.who === "bot" && (m.sources?.length > 0 || m.follow?.length > 0) && (
                <div className="meta">
                  {m.sources?.length > 0 && <span>Sources: {[...new Set(m.sources.map((c) => c.source))].join("; ")}</span>}
                  {m.follow?.length > 0 && i === log.length - 1 && (
                    <div className="suggestions">{m.follow.map((f) => <button key={f} className="chip" onClick={() => ask(f)}>{f}</button>)}</div>
                  )}
                </div>
              )}
            </div>
          ))}
          {busy && <div className="bubble bubble-bot muted">Working on it…</div>}
          <div ref={endRef} />
        </div>

        <form className="chat-input" onSubmit={(e) => { e.preventDefault(); ask(); }}>
          <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={(e) => { sendPhoto(e.target.files?.[0]); e.target.value = ""; }} />
          <button type="button" className="btn btn-icon" onClick={() => fileRef.current?.click()} aria-label="Attach a leaf photo" disabled={busy}><ImagePlus size={18} /></button>
          {speechOK && (
            <button type="button" className={`btn btn-icon ${listening ? "recording" : ""}`} onClick={listen} aria-label={listening ? "Stop listening" : "Speak your question"} aria-pressed={listening}>
              {listening ? <Square size={16} /> : <Mic size={18} />}
            </button>
          )}
          <label className="sr-only" htmlFor="ask">Your question</label>
          <textarea id="ask" className="control" rows={1} value={text} placeholder={listening ? "Listening…" : "Ask about irrigation, weather, pests or your crop stage"}
            onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } }} />
          <button className="btn btn-primary" disabled={busy || !text.trim()}><Send size={16} />Ask</button>
        </form>
      </div>
      {!speechOK && <p className="muted">Voice input needs Chrome or Edge.</p>}
    </>
  );
}
