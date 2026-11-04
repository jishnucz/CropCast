import os
import io
from pathlib import Path
from PIL import Image
import numpy as np
import logging
from transformers import BlipProcessor, BlipForConditionalGeneration

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────
# Models
#   BLIP                  - generic image captioning (crop-type fallback)
#   Plant-Disease ViT     - real fine-tuned classifier on PlantVillage
#                           Classes: 13 (Corn/Potato/Rice/Wheat diseases
#                           + Healthy + Invalid)
# ──────────────────────────────────────────────────────────────────────

# BLIP (crop-type identification)
processor   = None
blip_model  = None

# Plant-disease classifier
DISEASE_MODEL_ID = "wambugu71/crop_leaf_diseases_vit"
disease_processor = None
disease_model     = None


def load_blip_model():
    global processor, blip_model
    try:
        logger.info("Loading BLIP model for crop classification...")
        processor  = BlipProcessor.from_pretrained("Salesforce/blip-image-captioning-base")
        blip_model = BlipForConditionalGeneration.from_pretrained("Salesforce/blip-image-captioning-base")
        logger.info("BLIP model loaded successfully")
        return True
    except Exception as e:
        logger.error(f"Error loading BLIP model: {str(e)}")
        return False


def load_disease_model():
    """Load the fine-tuned plant-disease ViT classifier."""
    global disease_processor, disease_model
    try:
        from transformers import AutoImageProcessor, AutoModelForImageClassification
        logger.info(f"Loading disease classifier: {DISEASE_MODEL_ID}")
        disease_processor = AutoImageProcessor.from_pretrained(DISEASE_MODEL_ID)
        disease_model     = AutoModelForImageClassification.from_pretrained(DISEASE_MODEL_ID)
        disease_model.eval()
        logger.info(f"Disease classifier loaded ({len(disease_model.config.id2label)} classes)")
        return True
    except Exception as e:
        logger.error(f"Disease model load failed: {e}")
        disease_processor = None
        disease_model     = None
        return False


def _parse_disease_label(label: str) -> dict:
    """PlantVillage-style labels: 'Rice___Leaf_Blast' -> crop, disease, healthy?"""
    if "___" in label:
        crop_raw, _, disease_raw = label.partition("___")
        crop    = crop_raw.replace("_", " ").strip().title()
        disease = disease_raw.replace("_", " ").strip()
    else:
        crop, disease = "Unknown", label
    is_healthy = "healthy" in disease.lower()
    is_invalid = label.strip().lower() == "invalid"
    return {"crop": crop, "disease": disease,
            "is_healthy": is_healthy, "is_invalid": is_invalid}


def classify_disease(image) -> list | None:
    """Return every class with its probability, highest first (the UI shows the top 3 and the rice-only split), or None when the model is unavailable."""
    if disease_model is None or disease_processor is None:
        return None
    try:
        import torch
        inputs = disease_processor(images=image, return_tensors="pt")
        with torch.no_grad():
            logits = disease_model(**inputs).logits
        probs = torch.softmax(logits, dim=-1)[0]
        top   = torch.topk(probs, k=probs.shape[0])
        out = []
        for p, idx in zip(top.values.tolist(), top.indices.tolist()):
            raw = disease_model.config.id2label[idx]
            parsed = _parse_disease_label(raw)
            out.append({
                "label":       raw,
                "crop":        parsed["crop"],
                "disease":     parsed["disease"],
                "is_healthy":  parsed["is_healthy"],
                "is_invalid":  parsed["is_invalid"],
                "confidence":  float(p),
            })
        return out
    except Exception as e:
        logger.error(f"Disease prediction failed: {e}")
        return None


# A diagnosis is given only when all three hold; otherwise the farmer is told plainly why not. Tested on blank, noisy
# and coloured images (crop_classifier.self_check): without these gates the model called a plain green square
# "rice brown spot" and random noise "corn common rust".
MIN_CONFIDENCE = 0.60   # top class probability
PLANT_WORDS = ("leaf", "leaves", "plant", "grass", "rice", "paddy", "crop", "field", "stem", "seedling", "weed",
               "foliage", "tree", "palm", "banana", "coconut", "vegetable", "flower", "blade", "sprout", "bush", "vine")
ADVICE_IDS = {"Leaf Blast": "blast", "Brown Spot": "brown_spot"}  # rows of data/rice_practices.csv


def _practice(pid):
    import csv
    f = Path(__file__).resolve().parent.parent / "data" / "rice_practices.csv"
    for r in csv.DictReader(open(f, encoding="utf-8")):
        if r["id"] == pid:
            return {"title": r["title"], "text": r["text"], "source": r["source"]}
    return None


def diagnose(preds, caption):
    """Turn the classifier's probabilities into an honest verdict:
    not_leaf (the photo is not a clear leaf), not_rice (the checker only covers rice among Kerala crops),
    uncertain (no class is clearly ahead), healthy, or disease."""
    top = preds[0]
    looks_like_plant = any(w in (caption or "").lower() for w in PLANT_WORDS)
    base = {"model": DISEASE_MODEL_ID, "top_predictions": preds, "confidence": round(top["confidence"] * 100, 1),
            "crop": top["crop"], "disease": None, "is_healthy": None, "advice": None}
    if top["is_invalid"] or not looks_like_plant:
        return base | {"status": "not_leaf", "verdict": "This does not look like a clear photo of a leaf. Take one leaf, "
                                                       "close up, in daylight, filling most of the photo."}
    if top["crop"].lower() != "rice":
        return base | {"status": "not_rice", "verdict": "The checker only recognises rice leaves (leaf blast, brown spot, "
                                                       "healthy). For other crops, show the plant to your Krishi Bhavan."}
    if top["confidence"] < MIN_CONFIDENCE:
        return base | {"status": "uncertain", "verdict": f"Not sure: no answer is clearly ahead (best guess "
                                                        f"{top['disease']}, {round(top['confidence'] * 100)}%). Take a closer "
                                                        "photo of one leaf, or show it to your Krishi Bhavan."}
    if top["is_healthy"]:
        return base | {"status": "healthy", "is_healthy": True, "disease": "None (healthy)",
                       "verdict": "The leaf looks healthy to the model. It only knows leaf blast and brown spot, so "
                                  "other problems (sheath blight, bacterial blight, pests) are not ruled out."}
    return base | {"status": "disease", "is_healthy": False, "disease": top["disease"],
                   "verdict": f"Looks like {top['disease'].lower()} ({round(top['confidence'] * 100)}%). Confirm with your "
                              "Krishi Bhavan before spraying.",
                   "advice": _practice(ADVICE_IDS.get(top["disease"], ""))}


def classify_crop_from_image(image_file):
    """Leaf check: the disease classifier's verdict, gated by a caption check and a confidence threshold."""
    if processor is None or blip_model is None or disease_model is None:
        return {"success": False, "error": "The leaf checker is still loading. Please try again in a minute.",
                "crop": None, "confidence": None}
    try:
        data = image_file if isinstance(image_file, bytes) else image_file.read()
        image = Image.open(io.BytesIO(data)).convert("RGB")
        inputs = processor(images=image, return_tensors="pt")
        caption = processor.decode(blip_model.generate(**inputs, max_length=30)[0], skip_special_tokens=True)
        preds = classify_disease(image)
        if not preds:
            return {"success": False, "error": "The disease model could not read this photo.", "crop": None,
                    "confidence": None}
        d = diagnose(preds, caption)
        ok = d["status"] in ("healthy", "disease")
        return {"success": True, "caption": caption, "crop": "Rice" if ok else "Unknown",
                "confidence": d["confidence"] if ok else None, "disease": d,
                "health": {"status": d["status"], "issues": [d["disease"]] if d["status"] == "disease" else []}}
    except Exception as e:
        logger.error(f"Error classifying crop: {e}")
        return {"success": False, "error": f"Error processing image: {e}", "crop": None, "confidence": None}


def self_check():
    """The gates on synthetic inputs (no model needed)."""
    P = lambda label, c, crop="Rice", healthy=False, invalid=False: {"label": label, "crop": crop, "disease": label,
                                                                     "is_healthy": healthy, "is_invalid": invalid, "confidence": c}
    assert diagnose([P("Brown Spot", 0.9)], "a green background with a white border")["status"] == "not_leaf"
    assert diagnose([P("Common Rust", 0.9, crop="Corn")], "a leaf with spots")["status"] == "not_rice"
    assert diagnose([P("Brown Spot", 0.45)], "a close up of a leaf")["status"] == "uncertain"
    d = diagnose([P("Leaf Blast", 0.8)], "a green leaf with brown spots")
    assert d["status"] == "disease" and d["advice"]["title"].lower().startswith("blast"), d
    assert diagnose([P("Healthy", 0.9, healthy=True)], "rice plant leaves")["status"] == "healthy"
    assert diagnose([P("Invalid", 0.9, crop="Unknown", invalid=True)], "a leaf")["status"] == "not_leaf"


# Initialize on startup
def initialize():
    load_blip_model()
    load_disease_model()
