# How to verify the recognition results

Everything below runs from the repository root. Recogniser outputs are committed under
`results/recognition/`, so each number can be checked without re-running a model, and
re-run with your own API key.

## 1. Single handwritten names (RxHandBD, labelled)

| What | File | How it was made |
|---|---|---|
| Gemini readings of 600 crops | `results/recognition/gemini_rxhandbd.csv` | `python -m src.recognize rxhandbd --dir "<RxHand Original>" --limit 600` (model `gemini-3.5-flash-lite`, prompt `prompts/vlm_crop.txt`, seeded sample) |
| Scores, confusion model | `results/recognition/confusion_gemini.json` | `python -m src.recognize score --pred results/recognition/gemini_rxhandbd.csv` |
| Through Stage N | `results/tables/real_readings_*.csv/json` | `python -m src.real_readings` |
| Claude check on 30 of the same crops | `results/recognition/claude_rxhandbd_selftest30.csv` | read by Claude in an interactive session from a contact sheet, labels hidden; an informal check only |

Same crops through Claude via the API (reproducible):

```
set ANTHROPIC_API_KEY=...      (PowerShell: $env:ANTHROPIC_API_KEY = "...")
python -m src.recognize rxhandbd --dir "<RxHand Original>" --limit 600 --engine claude
python -m src.recognize score --pred results/recognition/claude_rxhandbd.csv
```

## 2. Real prescription pages (200-page set, YOLO medicine-name boxes)

```
python -m src.recognize crop --images <Dataset>/images --labels <Dataset>/labels   # 1,086 crops
python -m src.recognize run                                                        # Gemini -> results/recognition/gemini_pages.csv
python -m src.recognize run --engine claude --out results/recognition/claude_pages.csv
```

`results/recognition/claude_pages_chat.csv` is a first Claude reading of all 1,086 crops,
made in an interactive session from numbered contact sheets
(`python -m src.page_readings sheets`), 24 crops per sheet, with no labels available.
The raw readings are in `claude_pages_chat_raw.txt` (`page-position|reading`, `?` marks an
unsure reading) and were matched with `python -m src.page_readings match`. Because it was not
an API call it cannot be re-run exactly; use the `--engine claude` run above to reproduce it.

There is no transcription for these pages. The reference is the pharmacist's verification of
43 pages (Part A of the review form, `data/validation/pharmacist_answers_final_2026-12-14.csv`):
names he confirmed keep the reading shown to him, names he corrected take his correction, and
unclear names are left out (237 names). Because he saw the reading while checking, the reference
is used to score Gemini and the normalisers. Reproduce with:

```
python -m src.norm_v2_eval
```

Outputs: `results/tables/norm_v2_summary.json` (all numbers),
`results/tables/pages_verified_reference.csv` (the reference with generics from both normalisers),
`results/tables/pages_gemini_vs_reference.csv` (Gemini name by name, plain vs v2 outcome).
`src/page_readings.py score` scores any reader against a human reading file in the same way.

## 3. Review materials

* `python tools/build_review_assets.py --dataset <Dataset> --pages <list>` builds the blind review
  page and the data for the mobile pharmacist form (`tools/pharmacist_form/`).
* `python tools/pharmacist_workbook.py ...` builds the fillable PDF version.

Prescription images belong to their datasets and are not stored in this repository.
