# Journal version: work log

Target: PLOS ONE (recommended by the supervisor, 24 December 2026; open access, fee waived for
Research4Life Group A if requested at submission).
Backups: PLOS Digital Health, International Journal of Medical Informatics, Health Informatics Journal.

Authors: Niyaz Ahmad Khan, Eshrath Jahan Esha, Md. Tanvir Haider Rabby, Ruhul Amin.
Corresponding author: Niyaz Ahmad Khan (ORCID 0009-0006-9791-9735).

## Files

| Path | What |
|---|---|
| `manuscript/manuscript.tex` | Manuscript source, PLOS LaTeX template (build notes at the top) |
| `manuscript/supporting_information.tex` | S1 to S4 Table and S1 Appendix |
| `manuscript/figures/` | Fig1 to Fig8 and S1 to S3 Fig (PNG; TIFF copies are made for submission) |
| `manuscript/*_review_copy.pdf` | Draft with figures in place, for reading |
| `../../src/journal_analyses.py` | Severity-weight sensitivity, baseline name matchers, clustered name-level models |
| `../../src/journal_figures.py` | S3 Fig |
| `../../results/tables/journal_*.json, *.csv` | Results of the two analyses |
| `../pharmacist/journal_tasks_Dec2026.xlsx` | Blank workbook sent to the pharmacist co-author |

## Log (newest first)

| Date | Work | Result |
|---|---|---|
| 2026-12-25 | Release 1.0.0 prepared for Zenodo | DDInter licence (CC BY-NC-SA 4.0) named in NOTICE.md; thesis, draft paper and internal notes left out of the archive (they stay on GitHub); corresponding author email updated |
| 2026-12-24 | v4 checked against the full PLOS ONE guidelines, template 3.6 and published PLOS ONE papers | Template lines updated; journal abbreviations, p-value format, significance level and software versions added; rINN drug names; four PLOS ONE papers cited; full regression results as S2 Table |
| 2026-12-24 | Regression corrected (`name_models` in `src/journal_analyses.py`) | Standard errors now clustered by brand. Pool B: look-alike neighbours do not clearly raise overall failure (OR 1.07, p = 0.067; the thesis gave p < 0.001), but do raise the odds of becoming a different drug (OR 1.94, 95% CI 1.58-2.38) |
| 2026-12-24 | Manuscript v4 for PLOS ONE | New plain title; Author summary removed; AI-tool disclosure moved to its own Methods section (PLOS rule); ethics statement reworded; references before supporting information; supporting files split and named S1_Table to S1_Appendix; handwriting samples credited to RxHandBD (MIT) |
| 2026-12-24 | Data sharing | PLOS does not accept access controlled only by an author; code and data stay public on GitHub, with a Zenodo DOI to come |
| 2026-12-22 | Two new analyses | Weight sensitivity: pool B slope -3.91 (equal 1/1/1), -3.92 (main 3/2/1), -3.93 (steep 9/3/1); real-page SWR 0.70 / 0.76 / 0.83 with plain matching (main reference). Baseline matchers at 69.7% correct: Levenshtein 2.2% wrong drugs, Jaro-Winkler 4.6%, Indel 5.2%, phonetic 14.4%. Safety-aware rules on Levenshtein: 71.8% correct, 1.8% wrong (held-out 88 correct, 1 wrong). Added to draft v3 as exploratory |
| 2026-12-22 | Pharmacist tasks emailed | Task A: generics for the 237 verified names (independent reference). Task B: 44 more pages read by Gemini (254 lines). Reply requested around 5 January 2027 |
| 2026-12-22 | Ethics letter drafted | For the CSE department to issue; manuscript statement waits for it |
| 2026-12-22 | Zenodo files | `.zenodo.json`, `CITATION.cff`, MIT `LICENSE` added; DOI comes from the first GitHub release after linking Zenodo |
| 2026-12-22 | Authors, ORCID, student email; earlier synthetic-data paper cited (Methods and Discussion) | Draft v2 |
| 2026-12-22 | Manuscript v1 in PLOS format from thesis v10.6 | 8 figures, 8 tables; numbers checked against the thesis |
| 2026-12-22 | Journals compared on fit, rank and cost | PLOS Digital Health first |

## Still needed before submission

- Signed ethics letter (department, or the university ethics committee).
- Pharmacist's Task A and Task B, then rerun the real-page analysis on the larger, independent reference.
- Zenodo DOI in the manuscript.
- Confirm the Claude model name and that the 30-crop comparison was blind.
- Cover letter, suggested reviewers, approval of the final text by all four authors.
- Preprint on arXiv or medRxiv at submission.
