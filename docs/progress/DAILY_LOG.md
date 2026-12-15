# RxSafe Daily Research Log

> **Note:** Earlier team logs from September–October 2026 are preserved in [docs/log/](../log/). Entries below record verified work starting December 8, 2026.

---

## 2026-12-08

### Work Actually Completed
- **Repository & Data Audit:**
  - Audited all source modules, tests, configuration, datasets, and existing run artifacts.
  - Verified local datasets on disk: `data/processed/gold_brands.csv` (128 unique brands, 68 unique split generics, 10 combination products), `data/processed/ddinter_cleaned.csv` (160,235 unique unordered pairs across 1,939 drugs), and `data/raw/medicine_sample_7rows.csv` (7 sample rows).
  - Confirmed external datasets listed in `data/README.md` (`catalogue_2026-09-25/medicine.csv`, `dgda_2026-09-25/`, `prescriptions_200/`, `rxhandbd/`, `bd_prescription_78/`) are not present on disk.
  - Created git checkpoint branch `backup-pre-priority1` at commit `e9fb045`.
- **Priority 1 — Catalogue Loading & Brand Normalization (`46da2f7`):**
  - Updated `config.yaml` paths (`paths.catalogue` → `data/processed/gold_brands.csv`, `paths.ddinter` → `data/processed/ddinter_cleaned.csv`), preserved `paths.catalogue_external` for drop-in compatibility, and added `experiment.seed: 42`.
  - Hardened `src/catalogue.py`: added `load_config()`, `resolve_catalogue_path()`, `get_catalogue_stats()`, empty/NaN generic filtering, deterministic `mergesort` ordering, empty-DataFrame schema preservation, `dict.fromkeys` deduplication in `split_combo()`, and safer default CLI output (`data/interim/catalogue_expanded.csv`).
  - Fixed `src/normalize.py`: sorted `build_index()`, added `O(1)` `build_brand_lookup()` and `BrandNormalizer`, deduplicated `matched_generic` lists, added matched-brand tracking (`query_clean`, `matched_brand`, `best_candidate`, `matched_generic`, `score`, `abstained`), and added threshold validation.
  - Expanded `tests/test_catalogue.py` (11 tests) and created `tests/test_normalize.py` (6 tests), verifying 128/128 `gold_brands.csv` self-normalization at threshold `0.85`.
- **Priority 2 — DDI Synonym Mapping & Safety Screening (`d8c7d4f`):**
  - Updated `src/ddi.py` with `GENERIC_SYNONYMS` and `canonicalize_generic()` mapping INN/BAN names to DDInter equivalents (`paracetamol` → `acetaminophen`, `aluminium hydroxide` → `aluminum hydroxide`, `glibenclamide` → `glyburide`, `cephradine` → `cefradine`, `vitamin d3` → `cholecalciferol`, plus `frusemide`, `aciclovir`, `amoxycillin`, `cefalexin`, `albuterol`, `clavulanate`), `include_unknown` filtering, and self-interaction guards.
  - Completed `src/screen.py`: deterministic canonical deduplication in `check_interactions()`, synonym-deduplicated `check_polypharmacy()`, curated `ANTIMICROBIAL_CLASSES` + `check_antimicrobial()` (flagging same-class redundant pairs as `major` and cross-class co-prescribed pairs as `moderate`, excluding `clavulanic acid`), and unified `screen_prescription()`.
  - Created `tests/test_screen.py` (8 tests), including real-data verification against `data/processed/ddinter_cleaned.csv`.
- **Release Reconciliation & Documentation:**
  - Created `docs/progress/DAILY_LOG.md` and updated `README.md` with verified architecture, implementation status, dataset statistics, commands, and limitations.

### Files Changed
- `config.yaml` (modified)
- `src/catalogue.py` (modified)
- `src/normalize.py` (modified)
- `src/ddi.py` (modified)
- `src/screen.py` (modified)
- `tests/test_catalogue.py` (modified)
- `tests/test_normalize.py` (created)
- `tests/test_screen.py` (created)
- `docs/progress/DAILY_LOG.md` (created)
- `README.md` (modified)

### Commands Executed
- `git branch backup-pre-priority1`
- `python -m pytest -v`
- `git add ... && git commit -m "feat: harden catalogue loading and brand normalization"` (`46da2f7`)
- `git add ... && git commit -m "feat: add DDInter synonym mapping and safety screening detectors"` (`d8c7d4f`)

### Exact Test Results
- `python -m pytest -v`: **25 passed** (`tests/test_catalogue.py`: 11 passed; `tests/test_normalize.py`: 6 passed; `tests/test_screen.py`: 8 passed).

### Experiments Actually Run
- None. Only unit and data-integrity verification tests were executed. No CER 0–20% error-propagation sweep or clinical prescription validation has been run yet.

### Results Generated & File Locations
- No new experiment output tables or figures generated today.
- Existing historical artifact `results/runs/20260930_015630/normalization.csv` (from the earlier 7-row sample-catalogue run) remains preserved unmodified.

### Remaining Issues & Next Tasks
1. **Fix `src/metrics.py`:** Add `rx_id` scoping so identical drug pairs across distinct prescriptions do not collide; support polypharmacy and antimicrobial alert metrics, F1, per-severity recall, and bootstrap confidence intervals.
2. **Implement `src/inject.py`:** Seeded character-level error injection (insertions, deletions, substitutions, transpositions) calibrated to target CER 0–20%.
3. **Implement CER propagation experiment in `src/experiment.py` and integration tests in `tests/test_pipeline.py`:** Run repeated seeded evaluations, compute bootstrap CIs, perform error decomposition, and export reproducible CSV/JSON tables and figures under `results/tables/` and `results/figures/`.
4. **GitHub remote synchronization:** Resolve environment SSL/network access (`schannel: SEC_E_UNTRUSTED_ROOT` encountered during `git fetch`/`ls-remote`) if pushing from a local terminal outside the sandbox.

## 2026-12-08 (afternoon)

- Planned: get the propagation curve, decomposition and control done today.
- Did: full BD catalogue from medicinedb (11,999 brands) with DDInter name
  mapping (`src/build_catalogue.py`, `src/generic_names.py`); `src/inject.py`
  (seeded visual/uniform/estimated confusion); rx-scoped `src/metrics.py` with
  SWR + bootstrap; simulated Rx (`src/make_rx.py`); experiment engine
  (`src/propagation.py`) and CLI modes; figures/tables (`src/figures.py`);
  Gemini Stage R (`src/recognize.py`). 31 tests pass. Results: `results/RESULTS.md`.
- Pre-registration note (written after the first pass, so not a true
  pre-registration): expected a knee in the curve; observed a near-linear decline.
- Blocked by: real Stage R numbers need Gemini runs on my laptop; 2024 catalogue.
- Tomorrow: Gemini on RxHandBD test set -> measured CER + confusion model ->
  rerun propagation with `results/recognition/confusion_gemini.json`; start Ch. 4-5.

## 2026-12-10 to 2026-12-14

See `docs/log/2026-12-10-niyaz.md` and `docs/log/2026-12-14-niyaz.md`. In short: Gemini
RxHandBD run completed (600); real pages read (Claude 1,086, Gemini 498); pharmacist review
returned; improved normaliser v2 (`src/normalize_v2.py`, `src/norm_v2_eval.py`); real-page
evaluation against the pharmacist-verified reference; references checked; thesis v10 revised
for reviewer comments a–i (`docs/review/`); 37 tests pass.

### 2026-12-15
Supervisor and reviewer comments addressed in thesis v10.1: prescription pages and word
crops shown in the dataset section; precision, recall, F1, SWR and CER defined as
equations; new Figure 3.1; "choice of recogniser" paragraph (why a pre-trained reader);
look-alike subsection with real crops and a catalogue-wide count (Finding 13); longer
introduction (background, motivation, contributions) and literature review (new section on
medication errors and electronic prescribing, 11 new verified references, summary table).
KT/KCl normaliser fix and updated real-page numbers (Finding 12). 38 tests pass.
Pre-defence slides rebuilt on the 8-section outline; script split between Esha (slides
1-11) and Niyaz (slides 12-21).
Later on 2026-12-15 (v10.2): Figure 3.1 redrawn as a five-step work-procedure tree (the
pipeline figure moved to Section 3.3); bold removed from running text; Appendix B kept on
the same page as Appendix A; every table checked against `results/tables/`. Correction:
the propagation slope is about 3.9 SWR points per point of achieved medicine-name CER
(pool B), not 3.5 (3.5 matched the target CER, not the achieved CER the figure plots);
Table 4.2 now labels its column "Target CER" and gives the achieved values. Reference
numbering fixed (a citation in a table caption had been numbered first).
