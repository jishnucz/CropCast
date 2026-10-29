/** Leaf check: photo or short video of a leaf, analysed by a leaf-disease classifier (ViT) and an image captioner (BLIP).
 * Data: POST /classify-crop and POST /api/analyze-video. Probabilities shown are the classifier's softmax outputs. */
import { useEffect, useRef, useState } from "react";
import { Camera, Upload, Video, X, AlertTriangle, Info, CheckCircle2 } from "lucide-react";
import { API } from "../config";

const RICE_INFO = {
  "Leaf Blast": "Diamond-shaped grey lesions with brown margins. Favoured by long leaf wetness, cool nights and heavy nitrogen. Avoid extra urea; consult the Krishi Bhavan about a recommended fungicide.",
  "Brown Spot": "Oval brown spots, often on nutrient-poor or water-stressed crops. Correct potassium and silicon deficiency and keep water levels steady.",
};

function Bar({ p }) {
  return <div className={p >= 0.6 ? "bar high" : p >= 0.3 ? "bar mod" : "bar"}><i style={{ width: `${Math.round(p * 100)}%` }} /></div>;
}

export default function CropDiseaseDetector() {
  const [crop, setCrop] = useState("rice");
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const [over, setOver] = useState(false);
  const [ready, setReady] = useState(null);
  const camRef = useRef(null), imgRef = useRef(null), vidRef = useRef(null);

  useEffect(() => {
    fetch(`${API}/api/health`).then((r) => r.json()).then((h) => setReady(h.disease_model_ready && h.image_model_ready)).catch(() => setReady(false));
  }, []);
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

  const pick = (f) => {
    if (!f || !(f.type.startsWith("image/") || f.type.startsWith("video/"))) return setErr("Choose an image or a video file.");
    setFile(f); setPreview(URL.createObjectURL(f)); setRes(null); setErr(null);
  };
  const clear = () => { setFile(null); setPreview(null); setRes(null); setErr(null); };

  const analyse = async () => {
    setBusy(true); setErr(null);
    try {
      const form = new FormData(); form.append("file", file);
      const isVideo = file.type.startsWith("video/");
      const d = await (await fetch(`${API}${isVideo ? "/api/analyze-video" : "/classify-crop"}`, { method: "POST", body: form })).json();
      if (!d.success) throw new Error(d.error || "The file could not be analysed.");
      setRes({ ...d, isVideo });
    } catch (e) {
      setErr(e.message === "Failed to fetch" ? "Cannot reach the server. Check that the backend is running." : e.message);
    } finally {
      setBusy(false);
    }
  };

  const dz = res?.disease;
  const preds = dz?.top_predictions || [];
  const mismatch = dz && !dz.verdict && crop === "rice" && dz.crop && dz.crop.toLowerCase() !== "rice";
  // P(class | rice) = p(class) / sum of p over rice classes
  const rice = preds.filter((p) => p.crop === "Rice");
  const riceTotal = rice.reduce((a, p) => a + p.confidence, 0);

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Leaf check</h1>
          <p>Photograph one affected leaf in daylight, filling most of the frame. You get the most likely disease with its probability, and what to do next.</p>
        </div>
      </div>

      {ready === false && <div className="msg msg-warn"><AlertTriangle size={16} />The image models are still loading on the server or failed to load. Try again in a minute.</div>}

      <div className="grid-2">
        <div className="panel">
          <div className="panel-head"><h2>Your photo</h2>
            <div className="segmented" role="group" aria-label="Crop">
              <button aria-pressed={crop === "rice"} onClick={() => setCrop("rice")}>Rice</button>
              <button aria-pressed={crop === "other"} onClick={() => setCrop("other")}>Other crop</button>
            </div>
          </div>
          <div className="panel-body stack">
            {!preview ? (
              <div className={`drop ${over ? "is-over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
                onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files?.[0]); }}>
                <Upload size={26} aria-hidden="true" />
                <strong>Drop a photo or video here</strong>
                <p>JPG or PNG photo, or a short video of the field. On a phone, use Take photo.</p>
                <div className="btn-row" style={{ justifyContent: "center" }}>
                  <button className="btn btn-primary" onClick={() => camRef.current?.click()}><Camera size={16} />Take photo</button>
                  <button className="btn" onClick={() => imgRef.current?.click()}><Upload size={16} />Upload photo</button>
                  <button className="btn" onClick={() => vidRef.current?.click()}><Video size={16} />Upload video</button>
                </div>
              </div>
            ) : (
              <div className="preview">
                {file.type.startsWith("video/") ? <video src={preview} controls /> : <img src={preview} alt="Selected leaf" />}
                <button className="btn btn-icon" onClick={clear} aria-label="Remove"><X size={16} /></button>
              </div>
            )}
            <input ref={camRef} type="file" accept="image/*" capture="environment" hidden onChange={(e) => pick(e.target.files?.[0])} />
            <input ref={imgRef} type="file" accept="image/*" hidden onChange={(e) => pick(e.target.files?.[0])} />
            <input ref={vidRef} type="file" accept="video/*" hidden onChange={(e) => pick(e.target.files?.[0])} />
            {preview && !res && <button className="btn btn-primary btn-block" onClick={analyse} disabled={busy}>{busy ? "Analysing…" : "Analyse"}</button>}
            {err && <div className="msg msg-error"><AlertTriangle size={16} />{err}</div>}
          </div>
          <div className="panel-foot muted">
            {crop === "rice"
              ? "For rice the model recognises leaf blast, brown spot and healthy leaves. Other rice problems, such as sheath blight or bacterial blight, are not covered."
              : "The disease model covers rice, maize, potato and wheat only. For other crops you get a description of the photo, not a diagnosis."}
          </div>
        </div>

        <div className="panel">
          <div className="panel-head"><h2>Result</h2>{res?.isVideo && <span className="tag">{dz?.frames_agreeing ? `${dz.frames_agreeing} of ${dz.frames_with_leaf} frames agree` : `${res.frames_analyzed} frames checked`}</span>}</div>
          <div className="panel-body stack">
            {!res && <p className="muted">The result appears here after you analyse a photo.</p>}
            {res && dz?.verdict && <div className="msg msg-warn"><AlertTriangle size={16} />{dz.verdict}. Retake the photo closer to one leaf, in daylight.</div>}
            {res && dz && !dz.verdict && (
              <>
                <div className="stack" style={{ gap: 4 }}>
                  <span className="muted">Most likely</span>
                  <h2 style={{ fontSize: "1.5rem", display: "flex", alignItems: "center", gap: 8 }}>
                    {dz.is_healthy ? <CheckCircle2 size={22} color="var(--calm)" /> : <AlertTriangle size={22} color="var(--heat)" />}
                    {dz.is_healthy ? `Healthy ${dz.crop.toLowerCase()} leaf` : `${dz.disease} (${dz.crop.toLowerCase()})`}
                  </h2>
                </div>
                {mismatch && <div className="msg msg-warn"><AlertTriangle size={16} />The model thinks this is {dz.crop.toLowerCase()}, not rice. Check the photo, or treat the result with caution.</div>}
                <div>
                  <span className="muted">Top three of all {preds.length} classes</span>
                  {preds.filter((p) => !p.is_invalid).slice(0, 3).map((p) => (
                    <div className="hz" key={p.label} style={{ gridTemplateColumns: "minmax(140px,1fr) 2fr auto" }}>
                      <span>{p.is_healthy ? `${p.crop}, healthy` : `${p.crop}, ${p.disease}`}</span><Bar p={p.confidence} /><span className="bar-pct">{Math.round(p.confidence * 100)}%</span>
                    </div>
                  ))}
                </div>
                {crop === "rice" && riceTotal > 0 && (
                  <div>
                    <span className="muted">If this is a rice leaf (rice classes hold {Math.round(riceTotal * 100)}% of the model's probability)</span>
                    {rice.map((p) => (
                      <div className="hz" key={p.label} style={{ gridTemplateColumns: "minmax(140px,1fr) 2fr auto" }}>
                        <span>{p.is_healthy ? "Healthy" : p.disease}</span><Bar p={p.confidence / riceTotal} /><span className="bar-pct">{Math.round((p.confidence / riceTotal) * 100)}%</span>
                      </div>
                    ))}
                    {riceTotal < 0.3 && <p className="muted">The model is not confident this is rice, so treat this split with caution.</p>}
                  </div>
                )}
                {!dz.is_healthy && RICE_INFO[dz.disease] && <div className="msg msg-plain"><Info size={16} />{RICE_INFO[dz.disease]}</div>}
              </>
            )}
            {res && !dz && <div className="msg msg-plain"><Info size={16} />No diagnosis: the disease model is not available. The description below comes from the image captioner.</div>}
            {res?.caption && <div className="kv"><span>Photo shows</span><span style={{ textAlign: "right", fontWeight: 400 }}>{res.caption}</span></div>}
            {res?.health?.issues?.length > 0 && <div><h3>Visible signs</h3><ul className="muted">{res.health.issues.map((x) => <li key={x}>{x}</li>)}</ul></div>}
            {(res?.disease_recommendations?.length > 0 || res?.recommendations?.length > 0) && (
              <div><h3>What to do</h3><ul>{[...(res.disease_recommendations || []), ...(res.recommendations || [])].slice(0, 6).map((x) => <li key={x}>{x}</li>)}</ul></div>
            )}
            {res && <button className="btn" onClick={clear}>Check another leaf</button>}
          </div>
          {dz?.model && <div className="panel-foot muted">Classifier: {dz.model}. Probabilities are the model's own; confirm serious problems with the Krishi Bhavan.</div>}
        </div>
      </div>
    </>
  );
}
