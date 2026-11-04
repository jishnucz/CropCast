"""Morning alerts by Web Push (free: the browser vendors' push services, no SMS gateway), sent only when there is
something to act on: heavy rain or strong wind coming, a good day for a job that fits the crop and stage, or a pest
or disease the week's weather strongly favours.

A subscription stores the browser's push endpoint with the field (place or point, crop, season, sowing, variety,
stage) and the language; no name or phone number. Keys: a VAPID key pair created on first use in
backend/push_vapid.pem (gitignored). research/update.py calls send_morning() after the daily forecast is logged.
"""
import base64
import datetime as dt
import json
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEY_FILE = HERE / "push_vapid.pem"
SUBS_FILE = HERE / "push_subs.json"
CONTACT = "mailto:cropcast-alerts@example.invalid"  # shortcut: set a real contact address when the app is deployed
_lock = threading.Lock()

TEXT = {  # job lines and titles in the four app languages (alerts carry their own en/ml text from nwp_advisory)
    "en": {"title": "CropCast: {place}", "good": "Good day for {job} {day} (rain risk {r}%).",
           "spray": "spraying", "fertiliser": "top-dressing fertiliser", "drying": "harvest and drying",
           "scout": "Scout for {name} this week.", "tomorrow": "tomorrow"},
    "ml": {"title": "CropCast: {place}", "good": "{day} {job} നല്ല ദിവസം (മഴ സാധ്യത {r}%).",
           "spray": "മരുന്ന് തളിക്കാൻ", "fertiliser": "മേൽവളം ഇടാൻ", "drying": "കൊയ്ത്തിനും ഉണക്കലിനും",
           "scout": "ഈ ആഴ്ച {name} പരിശോധിക്കുക.", "tomorrow": "നാളെ"},
    "ta": {"title": "CropCast: {place}", "good": "{day} {job} நல்ல நாள் (மழை அபாயம் {r}%).",
           "spray": "தெளிக்க", "fertiliser": "மேலுரம் இட", "drying": "அறுவடை, உலர்த்த",
           "scout": "இந்த வாரம் {name} கண்காணிக்கவும்.", "tomorrow": "நாளை"},
    "hi": {"title": "CropCast: {place}", "good": "{day} {job} के लिए अच्छा दिन (बारिश का जोखिम {r}%)।",
           "spray": "छिड़काव", "fertiliser": "ऊपरी खाद", "drying": "कटाई और सुखाई",
           "scout": "इस सप्ताह {name} की निगरानी करें।", "tomorrow": "कल"},
}


def _vapid():
    from py_vapid import Vapid01
    with _lock:
        if not KEY_FILE.exists():
            v = Vapid01()
            v.generate_keys()
            v.save_key(str(KEY_FILE))
    return Vapid01.from_file(str(KEY_FILE))


def public_key():
    """The application server key the browser needs to subscribe (base64url, uncompressed P-256 point)."""
    from cryptography.hazmat.primitives import serialization
    raw = _vapid().public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _load():
    try:
        return json.loads(SUBS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(subs):
    tmp = SUBS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(subs, indent=0), encoding="utf-8")
    tmp.replace(SUBS_FILE)


def subscribe(sub, field, lang):
    """Add or update a subscription (one per browser endpoint). A field point is kept only to 0.01 deg (about 1 km):
    enough for its forecast, not an exact field location next to a device identifier (audit Q, risk 11)."""
    field = {**field, **{k: round(float(field[k]), 2) for k in ("lat", "lon") if field.get(k) is not None}}
    with _lock:
        subs = [s for s in _load() if s["subscription"]["endpoint"] != sub["endpoint"]]
        subs.append({"subscription": sub, "field": field, "lang": lang if lang in TEXT else "en",
                     "since": dt.date.today().isoformat()})
        _save(subs)
    return len(subs)


def unsubscribe(endpoint):
    with _lock:
        subs = _load()
        keep = [s for s in subs if s["subscription"]["endpoint"] != endpoint]
        _save(keep)
    return len(subs) - len(keep)


def message(f, field, lang):
    """The one-line morning alert for a forecast, or None when there is nothing to act on."""
    import nwp_advisory as N
    from decisions import JOBS
    T = TEXT.get(lang, TEXT["en"])
    from advisor_forecast import PLACE_ML
    place = PLACE_ML.get(f["location"], f["location"]) if lang == "ml" else f["location"]
    lines = [(a.get("text_ml") if lang == "ml" else None) or a["text"] for a in f.get("alerts", [])
             if a["kind"] in ("heavy_rain", "strong_wind")]
    stage = f["days"][0].get("rice_stage") if f["days"] else None
    jobs = ["spray"] + (["fertiliser"] if field.get("crop") != "rice" or stage in ("Vegetative", "Panicle") else []) + \
           (["drying"] if field.get("crop") == "rice" and stage in ("GrainFilling", "Maturity") else [])
    tomorrow = f["days"][0]["date"] if f["days"] else None
    for job in jobs:
        p = (f.get("plan") or {}).get(job)
        if job in JOBS and p and p.get("first_good") == tomorrow:
            r = f["days"][0]["work"]["risk"][job]
            lines.append(T["good"].format(job=T[job], day=T["tomorrow"], r=max(1, round(100 * r))))
    high = next((r for r in f.get("disease_risk", []) if r["level"] == "high"), None)
    if high:
        lines.append(T["scout"].format(name=high.get("title_ml") if lang == "ml" else high["title"]))
    if not lines:
        return None
    return {"title": T["title"].format(place=place), "body": " ".join(lines[:3]), "url": "/"}


def send_morning(dry_run=False):
    """Send each subscriber's alert if there is one; drop subscriptions the push service says are gone."""
    import nwp_advisory as N
    from pywebpush import WebPushException, webpush
    sent, skipped, gone, failed = 0, 0, [], 0
    vapid = None if dry_run else str(KEY_FILE)
    if not dry_run:
        _vapid()
    out = []
    for s in _load():
        fld = s["field"]
        try:
            kw = dict(season=fld.get("season"), sowing_date=fld.get("sowing_date"), crop=fld.get("crop", "rice"),
                      variety_days=fld.get("variety_days"), stage=fld.get("stage") or None, log_source="push")
            f = N.forecast(None, lat=fld["lat"], lon=fld["lon"], **kw) if fld.get("lat") is not None else N.forecast(fld["location"], **kw)
            msg = message(f, fld, s.get("lang", "en"))
        except Exception:
            failed += 1
            continue
        if not msg:
            skipped += 1
            continue
        out.append(msg)
        if dry_run:
            continue
        try:
            webpush(s["subscription"], json.dumps(msg, ensure_ascii=False), vapid_private_key=vapid,
                    vapid_claims={"sub": CONTACT}, ttl=6 * 3600)
            sent += 1
        except WebPushException as e:
            if getattr(e, "response", None) is not None and e.response.status_code in (404, 410):
                gone.append(s["subscription"]["endpoint"])
            else:
                failed += 1
    for ep in gone:
        unsubscribe(ep)
    return {"sent": sent, "nothing_to_say": skipped, "removed": len(gone), "failed": failed, "messages": out}


def self_check():
    f = {"location": "Palakkad", "alerts": [{"kind": "heavy_rain", "text": "Heavy rain possible on Thu.", "text_ml": "കനത്ത മഴ."}],
         "plan": {"spray": {"first_good": "2026-11-05"}}, "disease_risk": [],
         "days": [{"date": "2026-11-05", "rice_stage": "Panicle", "work": {"risk": {"spray": 0.08, "fertiliser": 0.02}}}]}
    m = message(f, {"crop": "rice"}, "en")
    assert m["body"].startswith("Heavy rain possible") and "spraying tomorrow (rain risk 8%)" in m["body"], m
    quiet = {**f, "alerts": [], "plan": {"spray": {"first_good": "2026-11-07"}}}
    assert message(quiet, {"crop": "rice"}, "en") is None  # nothing to act on: no notification
    assert message(f, {"crop": "rice"}, "ta")["body"].count("நாளை") == 1
