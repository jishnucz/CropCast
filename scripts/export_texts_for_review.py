"""Every farmer-facing text in one sheet for a KAU / TNAU scientist and native Malayalam, Tamil and Hindi reviewers.

Usage: python scripts/export_texts_for_review.py      Writes docs/review/farmer_texts_for_review.csv
Columns: where, key, english, malayalam, tamil, hindi, source, then empty review columns.
"""
import csv
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))


def i18n():
    """The app's real merged dictionary (i18n.js + i18n_more.js + i18n_tahi.js), bundled with the frontend's esbuild."""
    import json
    import subprocess
    import tempfile
    front = REPO / "frontend"
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "dict.cjs"
        subprocess.run(["npx", "esbuild", "src/i18n.js", "--bundle", "--format=cjs", f"--outfile={out}", "--log-level=error"],
                       cwd=front, check=True, shell=sys.platform == "win32")
        js = f"const d=require({json.dumps(str(out))}).DICT;process.stdout.write(JSON.stringify(d))"
        D = json.loads(subprocess.run(["node", "-e", js], capture_output=True, check=True, encoding="utf-8").stdout)
    return [("app interface", k, D["en"][k], D["ml"].get(k, ""), D["ta"].get(k, ""), D["hi"].get(k, ""), "") for k in D["en"]]


def advice():
    rows = csv.DictReader(open(REPO / "data" / "crop_weather_advice.csv", encoding="utf-8"))
    return [("weather advice", f"{r['crop']}/{r['stage']}/{r['hazard']}", r["advice"], r["advice_ml"], "", "", r["source"]) for r in rows]


def practices():
    out = []
    for f in ("rice_practices.csv", "crop_practices.csv"):
        for r in csv.DictReader(open(REPO / "data" / f, encoding="utf-8")):
            out.append(("crop practice (advisor)", f"{r.get('crop', 'rice')}/{r['id']}", f"{r['title']}: {r['text']}", "", "", "", r["source"]))
    return out


def rules():
    import nwp_advisory as N
    out = [("disease weather rule", f"{c}/{rid}", f"{title}: {action}", f"{title_ml}: {action_ml}", "", "", source)
           for c, rid, st, kind, title, title_ml, action, action_ml, source in N.DISEASE_RULES]
    out += [("strong-wind alert", crop, en, ml, "", "", "general agronomic guidance") for crop, (en, ml) in N.WIND_ALERT.items()]
    out += [("heavy-rain alert", crop, en, ml, "", "", "IMD heavy-rain categories; general agronomic guidance")
            for crop, (en, ml) in N.RAIN_ALERT.items()]
    return out


def main():
    out = REPO / "docs" / "review" / "farmer_texts_for_review.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = i18n() + advice() + practices() + rules()
    with open(out, "w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel shows Malayalam correctly
        w = csv.writer(f)
        w.writerow(["where", "key", "english", "malayalam", "tamil", "hindi", "source", "agronomy_ok", "malayalam_ok",
                    "tamil_ok", "hindi_ok", "correction"])
        w.writerows(rows)
    print(f"{len(rows)} texts -> {out.relative_to(REPO)}")
    assert len(rows) > 300


if __name__ == "__main__":
    main()
