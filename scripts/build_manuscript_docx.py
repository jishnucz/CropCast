"""Build docs/paper/CropCast_manuscript.docx from the Markdown manuscript (headings, paragraphs with bold/italic,
bullet lists, pipe tables and figures). Usage: python scripts/build_manuscript_docx.py"""
import re
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt

SRC = Path(__file__).resolve().parent.parent / "docs" / "paper" / "CropCast_manuscript.md"
OUT = SRC.with_suffix(".docx")
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)")


def runs(par, text):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            par.add_run(part[2:-2]).bold = True
        elif part.startswith("*"):
            par.add_run(part[1:-1]).italic = True
        elif part.startswith("`"):
            r = par.add_run(part[1:-1])
            r.font.name = "Consolas"
        else:
            par.add_run(part)


def main():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(11)
    lines = SRC.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln or ln == "---":
            i += 1
            continue
        if ln.startswith("#"):
            level = len(ln) - len(ln.lstrip("#"))
            doc.add_heading(ln.lstrip("#").strip(), level=min(level - 1, 3) if level > 1 else 0)
        elif ln.startswith("!["):
            m = re.match(r"!\[(.*?)\]\((.*?)\)", ln)
            img = (SRC.parent / m.group(2)).resolve()
            if img.exists():
                doc.add_picture(str(img), width=Cm(16))
            cap = doc.add_paragraph()
            runs(cap, m.group(1))
            cap.runs[0].italic = True if cap.runs else None
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            for r, cells in enumerate(rows):
                for c, txt in enumerate(cells):
                    par = t.cell(r, c).paragraphs[0]
                    runs(par, txt)
                    for run in par.runs:
                        run.font.size = Pt(8.5)
                        run.bold = run.bold or r == 0
            doc.add_paragraph()
            continue
        elif re.match(r"^\s*[-*] ", ln) or re.match(r"^\s*\d+\. ", ln):
            numbered = bool(re.match(r"^\s*\d+\. ", ln))
            par = doc.add_paragraph(style="List Number" if numbered else "List Bullet")
            runs(par, re.sub(r"^\s*([-*]|\d+\.) ", "", ln))
        else:
            par = doc.add_paragraph()
            runs(par, ln)
        i += 1
    doc.save(OUT)
    print("written", OUT)


if __name__ == "__main__":
    main()
