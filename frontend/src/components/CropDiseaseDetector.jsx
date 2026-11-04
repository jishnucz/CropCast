/** Leaf check: photo or short video of a leaf, analysed by a leaf-disease classifier (ViT) and an image captioner (BLIP).
 * Data: POST /classify-crop and POST /api/analyze-video. Every text comes from i18n (en/ml/ta/hi): the verdict is
 * built from the result's status and disease, so it follows the app language; the KAU card text stays English. */
import { useEffect, useRef, useState } from "react";
import { Camera, Upload, Video, X, AlertTriangle, CheckCircle2, Volume2 } from "lucide-react";
import { API } from "../config";
import { useLanguage } from "../LanguageContext";
import { speak } from "../utils/forecastText";

function Bar({ p }) {
  return <div className={p >= 0.6 ? "bar high" : p >= 0.3 ? "bar mod" : "bar"}><i style={{ width: `${Math.round(p * 100)}%` }} /></div>;
}

const DZ_KEY = { "Leaf Blast": "dz_blast", "Brown Spot": "dz_brownspot", Healthy: "dz_healthy" };

/** "Possible disease. Looks like leaf blast (92%). ..." in the app language, plus the action line (also used by the advisor). */
export function leafVerdict(dz, t) {
  const top = (dz.top_predictions || []).find((p) => !p.is_invalid);
  const name = (l) => (DZ_KEY[l] ? t(DZ_KEY[l]) : l);
  const pct = dz.confidence != null ? Math.round(dz.confidence) : top ? Math.round(top.confidence * 100) : "";
  const text = `${t(`lc_s_${dz.status}`)}. ${t(`lc_v_${dz.status}`, { disease: name(dz.disease || top?.disease || ""), p: pct })}`;
  const action = dz.status === "disease" ? t(dz.disease === "Leaf Blast" ? "lc_act_blast" : "lc_act_brownspot") : "";
  return { text, action };
}

export default function CropDiseaseDetector() {
  const { t, language, speechLang } = useLanguage();
  const [crop, setCrop] = useState("rice");
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const [over, setOver] = useState(false);
  const [ready, setReady] = useState(null);
  const camRef = useRef(null), imgRef = useRef(null), vidRef = useRef(null);
  const dzName = (label) => (DZ_KEY[label] ? t(DZ_KEY[label]) : label);

  useEffect(() => {
    fetch(`${API}/api/health`).then((r) => r.json()).then((h) => setReady(h.disease_model_ready && h.image_model_ready)).catch(() => setReady(false));
  }, []);
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

  const pick = (f) => {
    if (!f || !(f.type.startsWith("image/") || f.type.startsWith("video/"))) return setErr(t("lc_chooseFile"));
    if (f.size > (f.type.startsWith("video/") ? 30 : 8) * 1024 * 1024) return setErr(t("lc_tooBig"));
    setFile(f); setPreview(URL.createObjectURL(f)); setRes(null); setErr(null);
  };
  const clear = () => { setFile(null); setPreview(null); setRes(null); setErr(null); };

  const analyse = async () => {
    setBusy(true); setErr(null);
    try {
      const form = new FormData(); form.append("file", file);
      const isVideo = file.type.startsWith("video/");
      const r = await fetch(`${API}${isVideo ? "/api/analyze-video" : "/classify-crop"}`, { method: "POST", body: form });
      if (r.status === 413) throw new Error(t("lc_tooBig"));
      const d = await r.json();
      if (!d.success) throw new Error(t("lc_failed"));
      setRes({ ...d, isVideo });
    } catch (e) {
      setErr(e.message === "Failed to fetch" ? t("lc_noServer") : e.message);
    } finally {
      setBusy(false);
    }
  };

  const dz = res?.disease;
  const preds = dz?.top_predictions || [];
  const top = preds.find((p) => !p.is_invalid);
  const pct = dz?.confidence != null ? Math.round(dz.confidence) : top ? Math.round(top.confidence * 100) : null;
  const disagree = res?.isVideo && dz?.frames_with_leaf > 0 && dz?.status === "uncertain" && dz?.frames_agreeing === 0;
  const verdict = !dz ? "" : disagree ? t("lc_v_frames")
    : t(`lc_v_${dz.status}`, { disease: dzName(dz.disease || top?.disease || ""), p: pct ?? "" });
  const action = dz?.status === "disease" ? t(dz.disease === "Leaf Blast" ? "lc_act_blast" : "lc_act_brownspot") : "";

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>{t("lc_title")}</h1>
          <p>{t("lc_intro")}</p>
        </div>
      </div>

      {ready === false && <div className="msg msg-warn"><AlertTriangle size={16} />{t("lc_loading")}</div>}

      <div className="grid-2">
        <div className="panel">
          <div className="panel-head"><h2>{t("lc_yourPhoto")}</h2>
            <div className="segmented" role="group" aria-label={t("crop")}>
              <button aria-pressed={crop === "rice"} onClick={() => setCrop("rice")}>{t("crop_rice")}</button>
              <button aria-pressed={crop === "other"} onClick={() => setCrop("other")}>{t("lc_other")}</button>
            </div>
          </div>
          <div className="panel-body stack">
            {!preview ? (
              <div className={`drop ${over ? "is-over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
                onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files?.[0]); }}>
                <Upload size={26} aria-hidden="true" />
                <strong>{t("lc_drop")}</strong>
                <p>{t("lc_dropHint")}</p>
                <div className="btn-row" style={{ justifyContent: "center" }}>
                  <button className="btn btn-primary" onClick={() => camRef.current?.click()}><Camera size={16} />{t("lc_take")}</button>
                  <button className="btn" onClick={() => imgRef.current?.click()}><Upload size={16} />{t("lc_upload")}</button>
                  <button className="btn" onClick={() => vidRef.current?.click()}><Video size={16} />{t("lc_uploadVideo")}</button>
                </div>
              </div>
            ) : (
              <div className="preview">
                {file.type.startsWith("video/") ? <video src={preview} controls /> : <img src={preview} alt={t("lc_yourPhoto")} />}
                <button className="btn btn-icon" onClick={clear} aria-label={t("lc_remove")}><X size={16} /></button>
              </div>
            )}
            <input ref={camRef} type="file" accept="image/*" capture="environment" hidden onChange={(e) => pick(e.target.files?.[0])} />
            <input ref={imgRef} type="file" accept="image/*" hidden onChange={(e) => pick(e.target.files?.[0])} />
            <input ref={vidRef} type="file" accept="video/*" hidden onChange={(e) => pick(e.target.files?.[0])} />
            {preview && !res && <button className="btn btn-primary btn-block" onClick={analyse} disabled={busy}>{busy ? t("lc_analysing") : t("lc_analyse")}</button>}
            {err && <div className="msg msg-error"><AlertTriangle size={16} />{err}</div>}
          </div>
          <div className="panel-foot muted">{crop === "rice" ? t("lc_footRice") : t("lc_footOther")}</div>
        </div>

        <div className="panel">
          <div className="panel-head"><h2>{t("lc_result")}</h2>{res?.isVideo && <span className="tag">{dz?.frames_agreeing ? t("lc_framesAgree", { a: dz.frames_agreeing, b: dz.frames_with_leaf }) : t("lc_framesChecked", { n: res.frames_analyzed })}</span>}</div>
          <div className="panel-body stack">
            {!res && <p className="muted">{t("lc_resultHere")}</p>}
            {res && dz && (
              <>
                <div className={`msg ${dz.status === "healthy" ? "msg-plain" : "msg-warn"}`}>
                  {dz.status === "healthy" ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
                  <span><strong>{t(`lc_s_${dz.status}`)}.</strong> {verdict}</span>
                </div>
                <button type="button" className="btn btn-quiet" onClick={() => speak(`${t(`lc_s_${dz.status}`)}. ${verdict} ${action}`, speechLang)}>
                  <Volume2 size={14} />{t("listen")}</button>
                {preds.length > 0 && (
                  <details>
                    <summary className="muted">{t("lc_modelSaw")}</summary>
                    {preds.filter((p) => !p.is_invalid).slice(0, 3).map((p) => (
                      <div className="hz" key={p.label} style={{ gridTemplateColumns: "minmax(140px,1fr) 2fr auto" }}>
                        <span>{p.crop === "Rice" ? t("crop_rice") : p.crop}, {p.is_healthy ? t("dz_healthy") : dzName(p.disease)}</span><Bar p={p.confidence} /><span className="bar-pct">{Math.round(p.confidence * 100)}%</span>
                      </div>
                    ))}
                    <p className="muted">{t("lc_gate")}</p>
                  </details>
                )}
                {action && <div><h3>{t("lc_whatToDo")}</h3><p>{action}</p>
                  {dz.advice && (language === "en" ? <><p>{dz.advice.text}</p><p className="muted">{dz.advice.source}</p></>
                    : <details><summary className="muted">{t("lc_cardEnglish")}</summary><p>{dz.advice.text}</p><p className="muted">{dz.advice.source}</p></details>)}
                </div>}
              </>
            )}
            {res?.caption && language === "en" && <div className="kv"><span>{t("lc_photoShows")}</span><span style={{ textAlign: "right", fontWeight: 400 }}>{res.caption}</span></div>}
            {res && <button className="btn" onClick={clear}>{t("lc_another")}</button>}
          </div>
          {dz?.model && <div className="panel-foot muted">{t("lc_modelFoot", { model: dz.model })}</div>}
        </div>
      </div>
    </>
  );
}
