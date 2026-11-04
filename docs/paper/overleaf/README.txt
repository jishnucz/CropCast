CropCast manuscript - Overleaf / LaTeX source (Elsevier elsarticle format)

Upload to Overleaf: New Project > Upload Project > choose CropCast_overleaf.zip. Overleaf compiles main.tex
(pdfLaTeX + BibTeX) with no further setup.

Build locally: pdflatex main && bibtex main && pdflatex main && pdflatex main   (or: latexmk -pdf main)

Files: main.tex (manuscript), references.bib, figures/ (from research/paper_figures.py), highlights.txt
(Elsevier asks for 3-5 highlights of at most 85 characters each).

Target journal: Climate Services (Elsevier), set in \journal{...}. Its research papers need the Practical
implications section (at most 1,200 words, right after the abstract; here about 370) and stay under 8,000 words
(here about 5,900, without references).

Before submission:
- fill in the affiliation; add your guide as co-author (\author line) or in the acknowledgements;
- add a CRediT line for every co-author;
- rename the GitHub repository to CropCast (the data statement links github.com/jishnucz/CropCast) and archive a
  release on Zenodo; add the DOI to the data statement;
- check the generative-AI declaration says what Claude was used for.
All numbers come from the project's result files; regenerate them rather than editing by hand.
