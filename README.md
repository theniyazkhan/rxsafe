# RxSafe: Quantifying Recognition & Normalisation Error Propagation in Drug Safety Screening

**Thesis Project:** *From Ink to Alert: Quantifying Recognition and Normalisation Error Propagation in Automated Drug Safety Screening of Bangladeshi Handwritten Prescriptions*

RxSafe is a modular, reproducible Python research pipeline for measuring how character-level medicine-name errors propagate through brand-to-generic normalization into automated clinical drug safety screening (drug-drug interactions, polypharmacy, and antimicrobial stewardship).

---

## Research Objective

Automated screening of handwritten prescriptions passes through three sequential stages:

`Prescription Text / Recognition` → `Brand-to-Generic Normalisation` → `Clinical Safety Screening (DDI, Polypharmacy, Antimicrobial)`

Small character errors in a brand name can either cause normalization abstention (omission of an active ingredient) or false-brand substitution (hallucinating a different drug), silently dropping high-severity clinical alerts or triggering false alarms. RxSafe quantifies this end-to-end error propagation across controlled Character Error Rates (CER 0–20%) using precision, recall, severity-weighted recall, and error decomposition.

---

## Repository Structure & Pipeline Architecture

```text
rxsafe/
├── config.yaml                  # Paths, thresholds, screening settings, fixed seed
├── requirements.txt             # Python dependencies
├── data/
│   ├── README.md                # Data provenance and documentation
│   ├── raw/                     # Raw/sample datasets (gitignored except .gitkeep)
│   ├── interim/                 # Intermediate cleaned catalogue snapshots
│   ├── processed/               # Cleaned DDInter (160,235 pairs) & gold_brands (128 brands)
│   └── external/                # External DDInter download snapshot (2026-09-26)
├── src/
│   ├── catalogue.py             # Config loading, catalogue cleaning, combo splitting
│   ├── normalize.py             # Deterministic RapidFuzz brand-to-generic normalizer
│   ├── ddi.py                   # DDInter O(1) lookup with INN/BAN synonym mapping
│   ├── screen.py                # DDI, polypharmacy, and antimicrobial detectors
│   ├── metrics.py               # Precision, recall, severity-weighted recall
│   ├── inject.py                # [Pending] Controlled character-level error injection
│   ├── recognize.py             # [Pending] OCR/VLM wrappers
│   └── experiment.py            # [Partial] CLI runner; CER propagation pending
├── tests/
│   ├── test_catalogue.py        # Catalogue & config unit tests
│   ├── test_normalize.py        # Normalization determinism & gold-brand tests
│   ├── test_screen.py           # DDI synonym & 3-detector screening tests
│   └── test_pipeline.py         # [Pending] End-to-end propagation integration tests
├── docs/
│   ├── log/                     # Early research logs (Sept–Oct 2026)
│   └── progress/DAILY_LOG.md    # Current verified progress log
├── notebooks/                   # Exploration notebooks (data prep only)
└── results/
    ├── figures/                 # [Pending] Publication figures
    ├── tables/                  # [Pending] Summary metric tables
    └── runs/                    # Timestamped run outputs
```

---

## Current Implementation Status

| Component | Status | Verified Capabilities & Notes |
| :--- | :--- | :--- |
| `src/catalogue.py` | **Implemented & Tested** | Loads `brand`/`brand name` + `generic` schemas, splits combinations (`+`, `&`, ` and `, `/`, `,`), deduplicates & sorts deterministically, computes catalogue stats. |
| `src/normalize.py` | **Implemented & Tested** | Deterministic RapidFuzz `fuzz.ratio` matching, `O(1)` `BrandNormalizer`, duplicate-generic fix, matched-brand & candidate tracking, abstention thresholding (`0.85`). |
| `src/ddi.py` | **Implemented & Tested** | Bidirectional `O(1)` DDInter lookup (`160,235` pairs), INN/BAN→DDInter synonym canonicalization (`paracetamol`→`acetaminophen`, `aluminium hydroxide`→`aluminum hydroxide`, `glibenclamide`→`glyburide`, `cephradine`→`cefradine`, `vitamin d3`→`cholecalciferol`, etc.), self-interaction guard, configurable unknown-severity filtering. |
| `src/screen.py` | **Implemented & Tested** | Pairwise DDI detection, polypharmacy detection (`>= 5` unique canonical generics), and curated antimicrobial class screening (same-class `major` vs. cross-class `moderate`, excluding `clavulanic acid`). |
| `src/metrics.py` | **Partial (Needs Fix)** | Computes precision, recall, severity-weighted recall, and abstention rate for DDIs, but currently ignores `rx_id` across multi-prescription inputs and excludes polypharmacy/antimicrobial alerts. |
| `src/inject.py` | **Implemented & Tested** | Seeded visual-confusion / uniform / measured (JSON) character error injection. |
| `src/experiment.py` | **Implemented** | `--mode propagation|decomposition|control|drugs|all --pool A|B`. See `results/RESULTS.md`. Previously: | Supports basic `--mode normalize` and `--mode screen`; CER propagation loop, bootstrap CIs, error decomposition, and figure/table export are not yet implemented. |
| `src/recognize.py` | **Implemented, needs a run** | YOLO-box cropping + Gemini VLM reader + CER/confusion scoring. Run on a machine with internet and `GEMINI_API_KEY`. |

---

## Dataset Sources & Verified Counts

1. **DDInter Drug-Drug Interaction Snapshot** ([ddinter_cleaned.csv](data/processed/ddinter_cleaned.csv), downloaded 2026-09-26 from `https://ddinter.scbdd.com/download/`):
   - `160,235` unique unordered interaction pairs across `1,939` unique drugs (deduplicated from `222,383` rows across 8 ATC category files: A, B, D, H, L, P, R, V).
   - Severity distribution: `Moderate: 96,675`, `Unknown: 29,813`, `Major: 26,914`, `Minor: 6,833`.
2. **Gold Bangladeshi Brand List** ([gold_brands.csv](data/processed/gold_brands.csv)):
   - `128` unique Bangladeshi brand names mapping to `68` unique active generics (including `10` combination products).
3. **Sample Catalogue** ([medicine_sample_7rows.csv](data/raw/medicine_sample_7rows.csv), gitignored raw directory):
   - `7` sample brands (`9` expanded rows in [catalogue.csv](data/interim/catalogue.csv)).
4. **External Datasets Documented in [data/README.md](data/README.md) (Not Currently in Workspace):**
   - Full Assorted Medicine Dataset (`data/external/catalogue_2026-09-25/medicine.csv`), DGDA list (`data/external/dgda_2026-09-25/`), `prescriptions_200/`, `rxhandbd/`, and `bd_prescription_78/` are not committed to the repository and are not present locally.

---

## Installation & Execution

### Prerequisites & Setup
- Python 3.9+ (verified on Python 3.14.3)

```bash
git clone https://github.com/theniyazkhan/rxsafe.git
cd rxsafe
python -m venv venv
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
```

### Verified Commands

Run the full test suite:
```bash
python -m pytest -v
```

Run standalone module checks:
```bash
python -m src.ddi
python -m src.screen
python -m src.experiment --mode normalize --input data/processed/gold_brands.csv
```

---

## Tests & Reproducibility

- **Current Test Status:** `python -m pytest -v` passes **25 / 25** tests across [tests/test_catalogue.py](tests/test_catalogue.py) (11), [tests/test_normalize.py](tests/test_normalize.py) (6), and [tests/test_screen.py](tests/test_screen.py) (8).
- **Reproducibility Controls:**
  - Centralized parameters in [config.yaml](config.yaml) (`normalize.threshold: 0.85`, `screen.polypharmacy_threshold: 5`, `screen.count_unknown_severity_as_alert: true`, `experiment.seed: 42`).
  - Deterministic sorting (`mergesort`, sorted brand indexes, sorted canonical generic pairs) across catalogue loading, normalization, and safety screening.

---

## Known Limitations

- **Catalogue Scope:** Because the full `medicine.csv` (`21,714` rows) and DGDA registered drug list are not present on disk, current experiments operate on the `128`-brand curated list in `data/processed/gold_brands.csv` (while `config.yaml` and `src/catalogue.py` retain compatibility for `medicine.csv` if added).
- **No Clinical Image Validation Yet:** `data/raw/prescriptions_200/` and `data/raw/rxhandbd/` are not present locally, and no pharmacist-annotated prescription dataset or OCR/VLM evaluation has been executed yet.
- **Metrics & Experiment Pipeline Incomplete:** `src/metrics.py` still requires `rx_id`-keyed multi-prescription scoring, `src/inject.py` has not yet been implemented, and **no CER 0–20% propagation experiments have been run yet**.
