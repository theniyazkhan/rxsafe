# RxSafe: from ink to alert

**Thesis:** *From Ink to Alert: Quantifying Recognition and Normalisation Error Propagation in
Automated Drug Safety Screening of Bangladeshi Handwritten Prescriptions*
Niyaz Ahmad Khan and Eshrath Jahan Esha, Department of CSE, Metropolitan University, Sylhet.
Supervisor: Ruhul Amin.

RxSafe reads a handwritten medicine name, maps the Bangladeshi brand to its generic compounds,
and screens the prescription for drug–drug interactions (DDInter), polypharmacy and
antimicrobials. It is used as a measuring instrument: how do reading errors in medicine names
propagate into missed or false interaction alerts?

The full results, with the file behind every number, are in [`results/RESULTS.md`](results/RESULTS.md).
The thesis (final copy v10.6, LaTeX source and PDF) is in [`docs/thesis/`](docs/thesis/).

## Main results

| Finding | Value |
|---|---|
| Interaction signal lost per 1% character error in medicine names | 3.9 severity-weighted points (95% CI 3.8 to 4.0); no plateau between 0 and 20% |
| Gemini 3.5 Flash-Lite on 600 handwritten names (RxHandBD) | 61.8% exact, CER 14.3% |
| Severity-weighted recall at Gemini's error rate | 0.484 (catalogue brands), 0.226 (common brands) |
| Signal lost by normalisation alone (catalogue and DDInter gaps), common brands | 49% |
| Silent wrong-drug matches: plain -> safety-aware normaliser | 6.3% -> 2.7% (held-out 5 -> 1 of 136, exact McNemar p = 0.125) |
| Screen on 39 pharmacist-verified real prescriptions, Gemini + plain normaliser | SWR 0.756 to 0.811 (depends on the reference); all Major alerts found |
| Improved normaliser v2 on the same pages (Gemini readings) | correct 75.1% -> 79.8%, wrong drug 2.9% -> 1.2%, precision 0.886 -> 0.970; ranking against plain reverses with the reference, so exploratory |
| Pharmacist: Gemini substitutions a human reader would not make | 24 of 36 |

## Pipeline

```
handwritten crop --Stage R--> text --Stage N--> generic(s) --Stage S--> graded alerts --> score
                  recognize.py      normalize.py / normalize_v2.py   screen.py, ddi.py   metrics.py
```

In the controlled experiments Stage R is replaced by error injection (`inject.py`) at a set
character error rate, on simulated prescriptions sized like Bangladeshi audits (`make_rx.py`).

## Repository

```text
config.yaml              settings (threshold 0.85, seed 42, CER levels, repetitions)
src/
  build_catalogue.py     Bangladeshi brand catalogue (11,999 brands) mapped to DDInter names
  catalogue.py, generic_names.py   cleaning, combination splitting, salt words, synonyms
  recognize.py           Stage R: cropping, Gemini or Claude reader, scoring, confusion model
  normalize.py           Stage N: plain fuzzy, exact ("gold N") and safety-aware normalisers
  normalize_v2.py        Stage N v2: cleaning, generic names, abbreviations, safety rules
  ddi.py, screen.py      Stage S: DDInter lookup; DDI, polypharmacy, antimicrobial detectors
  inject.py              seeded error injection (visual, uniform, Gemini-measured)
  metrics.py             precision, recall, severity-weighted recall, bootstrap
  make_rx.py             simulated prescriptions (pools A and B)
  propagation.py, experiment.py    propagation, decomposition, control, drug-level analysis
  real_readings.py, real_rx.py, gemini_point.py   experiments on Gemini's real readings
  safe_norm_eval.py, safe_norm_heldout.py         safety-aware normaliser evaluation
  norm_v2_eval.py        normaliser v2 on RxHandBD and on pharmacist-verified real pages
  page_readings.py       real pages: contact sheets, matching readings, scoring readers
  harm.py, pharmacist_pack.py, gemini_harm_sheet.py, pharmacist_context.py   harm analysis, expert sheets
  robustness.py          prescription bootstrap, Unknown-severity sensitivity
  figures.py             figures and tables
  thesis_stats.py        thesis statistics: slopes with CI, exact McNemar, real-page reference check
  thesis_figures.py      thesis Figures 4.6 (Gemini confusion matrix) and 4.8 (reference sensitivity)
  journal_analyses.py    journal version: severity-weight sensitivity, baseline name matchers
  journal_figures.py     journal S3 Fig (baseline matchers)
tests/                   38 tests (pytest)
tools/                   blind review page, mobile pharmacist form, fillable PDF workbook
prompts/vlm_crop.txt     the recognition prompt
data/processed/          DDInter (160,235 pairs), catalogue, gold brands, simulated prescriptions
data/validation/         pharmacist's answers (anonymised)
results/                 RESULTS.md, tables/, figures/, recognition/ (all reader outputs), runs/
docs/                    VERIFY.md, work logs (log/), reviewer task sheet (review/), thesis (thesis/),
                         journal version (journal/: manuscript, work log)
```

Prescription images are not stored here; they belong to their datasets
(RxHandBD, Zenodo 10.5281/zenodo.18478741; 200-page set, Mendeley 10.17632/k62rfd23kz.2).

## Setup

```bash
git clone https://github.com/theniyazkhan/rxsafe.git
cd rxsafe
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q          # 38 passed
```

## Reproduce the results

Each command writes to `results/tables/` and `results/figures/` and logs a row in
`results/runs/index.csv`.

```bash
python -m src.build_catalogue                     # catalogue_bd.csv, catalogue_stats.json
python -m src.make_rx                             # 500 simulated prescriptions per pool
python -m src.experiment --mode all --pool A      # propagation, decomposition, control, drugs
python -m src.experiment --mode all --pool B
python -m src.real_readings                       # Gemini's 600 readings through Stage N
python -m src.gemini_point                        # screen at Gemini's error rate
python -m src.real_rx                             # prescriptions built from real readings
python -m src.safe_norm_eval                      # safety-aware normaliser
python -m src.safe_norm_heldout                   # held-out and brand-split checks
python -m src.norm_v2_eval                        # normaliser v2, real pages vs verified reference
python -m src.robustness                          # bootstrap CIs, Unknown sensitivity
python -m src.figures
python -m src.journal_analyses                    # journal: weight sensitivity, baseline matchers
python -m src.journal_figures
```

Recognition needs an API key and the images (see [`docs/VERIFY.md`](docs/VERIFY.md)):

```bash
python -m src.recognize rxhandbd --dir "<RxHand Original>" --limit 600     # Gemini
python -m src.recognize rxhandbd --dir "<RxHand Original>" --limit 600 --engine claude
python -m src.recognize crop --images <Dataset>/images --labels <Dataset>/labels
python -m src.recognize run                                                # page crops, Gemini
```

## Status (22 December 2026)

- All controlled experiments, the Gemini RxHandBD run (600/600) and the normaliser
  evaluations are complete.
- Gemini read 498 of the 1,086 real-page crops (84 pages) before its free-tier run stopped;
  Claude read all 1,086.
- Pharmacist review returned (43 pages verified, 36 real misreads, 10 simulated misreads,
  20 brands, 34 Unknown pairs). The physician could not take part.
- Thesis v10 revised for all reviewer comments (`docs/review/`), one reviewer cleared.
- Final copy v10.6 (18 December 2026): statistics (`src/thesis_stats.py`), method formulas,
  reference-sensitivity check and two added charts (`src/thesis_figures.py`); 59 pages.
- Journal version for PLOS Digital Health in progress (`docs/journal/`): manuscript draft v3
  with two new analyses (`src/journal_analyses.py`). Work log: `docs/journal/JOURNAL_LOG.md`.

## Limitations

Simulated prescriptions for the controlled experiments; one expert; a catalogue about four
years old (23% of verified real names cannot be mapped); DDInter taken as given; two general
vision-language readers, no fine-tuned specialist model.
