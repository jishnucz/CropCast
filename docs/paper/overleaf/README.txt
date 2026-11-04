CropCast manuscript - Overleaf / LaTeX source (Elsevier elsarticle format)

Upload to Overleaf: New Project > Upload Project > choose CropCast_overleaf.zip. Overleaf compiles main.tex
(pdfLaTeX + BibTeX) with no further setup.

Build locally: pdflatex main && bibtex main && pdflatex main && pdflatex main   (or: latexmk -pdf main)

Files: main.tex (manuscript), references.bib, figures/ (from research/paper_figures.py), highlights.txt
(Elsevier asks for 3-5 highlights of at most 85 characters each).

Before submission: fill in the author name, affiliation, e-mail, acknowledgements, repository URL / DOI and
confirm the generative-AI declaration. The target journal is set in \journal{...} (Climate Services); for a
Wiley journal such as Meteorological Applications, paste the body into that journal's Overleaf template.
All numbers come from the project's result files; regenerate them rather than editing by hand.
