# Pre-submission checks of the manuscript (5 November 2026)

What was checked before submission, what was found, and what is still for the author to do. The checks were run with
Claude (Anthropic), the AI assistant declared in the manuscript.

## 1. References
- All 32 references were looked up in Crossref (title, journal, volume, pages, DOI). Conference papers and books were
  checked by title. None is fabricated.
- **Fixed:** the author order of Messner et al. (2014) was wrong: Zeileis is third, Wilks fourth.
- DOIs were added for every journal article. Two DOIs with `<` `>` characters were left out because they break LaTeX.
- The author's own conference paper is now cited: Jishnu M and Shanmuga Priya S (2026), ICITIIT 2026, IEEE, pages 1–5,
  doi 10.1109/ICITIIT68860.2026.11499583.

## 2. Numbers
- `python -m research.reproduce paper_v1` regenerates every table from the frozen data. Every number matches within 1e-9.
- The retraining result re-ran from the frozen data and matched the committed `cadence.json` within 1e-9.
- **Counting errors fixed** (details in `docs/audit/analysis/bulletin_spot_check.md`):
  - "211 bulletins" were 211 issue dates; there are 350 bulletins.
  - The abstract's "1,652–1,701 matched days" are matched forecasts.
  - "264 station days with at least 64.5 mm" are 264 forecasts on 44 station days.
  - "45 days with at least 64.5 mm" are 45 forecasts on 31 station days.
  - Table 1's "957 / 949 / 654 station days" are days.
- A random sample of 5 bulletins (75 values) matched the PDFs.

## 3. Other corrections from a full read
- "Appendix Appendix A" (duplicated word).
- Section 3.1 said every method uses the ensemble mean, spread, season and location. In fact MOS and EMOS use the three
  forecasts and climatology, per lead.
- Section 3.3 said EMOS was "as good as or better than every alternative" in 2026. It is now "never significantly worse",
  because QRNN and the Transformer were marginally ahead for rain in 2026.
- Section 4.2 left LightGBM out of the "all five methods". It is now included (−0.173 mm, p < 0.001).
- Section 5.2 now reports that against ERA5 the neural models ranked first, and the ranking reversed at the stations. This
  also explains any difference from the conference paper, which used gridded data.
- Appendix A now says the LightGBM scores are slightly optimistic, because its settings were tuned on 2025 data inside the
  cross-validation.
- **Figures:**
  - Figure 1: the legend hid "Attappadi".
  - Figure 2: code names (`raw_ens`, `lgbm`) are replaced by method names.
  - Figures 4 and 5 said "CropCast" where the text says "served forecast"; Figure 5's panel titles were lowercase.
- **Wording:**
  - The title was changed.
  - "Point-scale" was taken out of the section headings.
  - Section 5.1 is now "Why a simple method was enough".
  - "Stayed dry" was corrected to "stayed below 5 mm".
  - The README gave 98–100% agreement between the two station decodings; the source file gives 99–100%.

## 4. Plagiarism
- **Web spot check:** four distinctive sentences from the paper were searched on the web. None was found elsewhere.
- **Full check:** run the manuscript through the institution's Turnitin or iThenticate before submission. Expect matches
  only on standard phrases and the journal's own declaration wording.
- **Self-overlap with the conference paper:** journals check new submissions against the authors' own earlier papers.
  - Compare the manuscript with the ICITIIT PDF. Rewrite any sentence that is the same.
  - Do not reuse a figure from it without IEEE permission; redraw it instead.
  - State in the cover letter that this is an extended version of the conference paper and what it adds.

## 5. AI use
- The manuscript declares the use of Claude (Anthropic), with the wording Elsevier asks for, and says the software was
  written with its assistance.
- **Style scan:** none of the words typical of machine-written text (delve, crucial, robust, furthermore, moreover and
  others) appear. Sentence lengths vary widely. Long run-in lists were turned into proper lists.
- AI detectors are unreliable. With the use declared, the journals' policies are met. Do not run the text through
  "humaniser" tools: hidden AI use is what counts as misconduct.
- The author should read the whole paper, rewrite parts in their own words where they wish, and be able to explain every
  result (`likely_questions_and_answers.md`).

## 6. For the author and the guide
1. **Co-authorship:** Shanmuga Priya S co-authored the conference version. Add her if she agrees (see the comment in
   `main.tex`), with her CRediT roles, and change "the author" to "the authors" in the declarations.
2. **Funding statement:** add one, for example "This research did not receive any specific grant", if that is true.
3. **Journal:** Meteorological Applications (best scope fit, double-blind review) or Climate Services.
4. **Repository:** rename the GitHub repository to CropCast and make it public; archive it on Zenodo on acceptance.
