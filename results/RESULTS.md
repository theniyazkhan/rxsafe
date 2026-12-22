# Results so far (generated 2026-12-08)

Regenerate everything with:

```bash
python -m src.build_catalogue          # full BD catalogue -> data/processed/catalogue_bd.csv
python -m src.make_rx                  # 500 simulated Rx per pool (seed 42)
python -m src.experiment --mode all --pool A
python -m src.experiment --mode all --pool B
python -m src.figures                  # results/tables/*.csv, results/figures/*.png
```

Settings: normalisation threshold 0.85 (RapidFuzz ratio), polypharmacy >= 5,
DDInter **graded** interactions only (Major/Moderate/Minor; "Unknown" excluded,
see Decision 1 below), 10 repetitions per CER, visual-confusion injection unless
stated. Every run is listed in `results/runs/index.csv`.

## Setup facts

| Item | Value | Source |
|---|---|---|
| Catalogue rows / unique brands | 17,540 / 11,999 | `tables/catalogue_stats.json` |
| Catalogue generic components found in DDInter | 59.2% | same |
| Gold brands (128) present in the catalogue | 79 (62%); 49 missing | `tables/gold_brands_missing_from_catalogue.csv` |
| Simulated Rx per pool, mean drugs | 500, 4.99 (A) / 5.22 (B) | `make_rx` (audits report 4.89-5.06) |

Pool A = common brands from `gold_brands.csv` with hand-verified generics, run
against the live catalogue (so catalogue gaps count as normalisation error).
Pool B = 300 catalogue brands whose generics all map to DDInter (normalisation of
clean names is perfect by construction, so recognition error is isolated).

## Finding 1: propagation curve (fig1, `tables/propagation_summary.csv`)

Pool B, severity-weighted DDI recall (SWR) vs medicine-name CER:
1% -> 0.974, 2% -> 0.949, 5% -> 0.843, 10% -> 0.656, 20% -> 0.316.
Roughly linear, about 3.9 SWR points lost per 1% of achieved name CER (pool B; 3.4 per point of target CER), with **no safe plateau**
(no knee). Precision stays high (0.97 at 10% CER): failure is overwhelmingly
*silent omission*, not false alarms. Visual-confusion and uniform-noise injection
give the same curve (difference < 0.01 at every level).

Pool A starts at SWR 0.506 with **zero** recognition error and falls to 0.404 at
5% CER and 0.292 at 10%.

## Finding 2: decomposition (fig3, `tables/decomposition.csv`)

Failure = 1 - SWR. "Gold N" = exact lookup, no fuzzy repair.

| Pool | CER | R only | N only | Both | Interaction |
|---|---|---|---|---|---|
| A | 2% | 0.23 | 0.49 | 0.53 | -0.19 |
| A | 5% | 0.49 | 0.49 | 0.60 | -0.38 |
| A | 10% | 0.73 | 0.49 | 0.71 | -0.51 |
| B | 2% | 0.23 | 0.00 | 0.05 | -0.18 |
| B | 5% | 0.51 | 0.00 | 0.16 | -0.35 |
| B | 10% | 0.76 | 0.00 | 0.34 | -0.41 |

* For real-world common brands (A), normalisation alone loses ~49% of severity
  weight, more than recognition error up to ~5% CER: **the hypothesis that
  normalisation dominates holds at realistic recogniser error rates**, driven by
  catalogue coverage (38% of gold brands absent) and DDInter coverage of South
  Asian generics.
* The interaction is strongly **negative**: fuzzy normalisation repairs most
  recognition errors (B at 5%: 0.51 failure without repair vs 0.16 with it).
  Errors do not simply add.

## Finding 3: token-accuracy control (fig4, `tables/control.csv`)

Corrupting only dose/form/duration tokens down to 93.7% (A) / 93.9% (B) line
character accuracy leaves SWR unchanged (A 0.506, B 1.000). Corrupting only
medicine names to a *higher* line accuracy of 98.1% (A) / 97.9% (B) cuts SWR to
0.30 (A) / 0.66 (B). Aggregate
character accuracy, the figure recognition papers report, does not predict
safety-screen performance.

## Finding 4: which names fail (`tables/drug_failure_*`)

Logistic model of per-name failure (pool B): CER coef 19.6, log(neighbours
within edit distance 2) +0.064 (p < 1e-4), name length -0.153 (p < 1e-80):
short names in dense orthographic neighbourhoods fail most. At 10% CER, the rate
of resolving to a *different real drug* rises from 0.1% (no neighbours) to 5.5%
(21+ neighbours). Failure rates by therapeutic system are similar (15-32%);
antimicrobials (20.8%) and cardiovascular drugs (18.5%) are **not** more
vulnerable than average. (Pool A: not being in the catalogue dominates,
coef -2.96.)

## Decisions for the supervisor

1. DDInter "Unknown" pairs (448 of 634 pairs among pool A generics, e.g.
   paracetamol + amoxicillin) are excluded from alerts. Option B: include them
   with weight 1 as a sensitivity analysis. Recommend A + report B in an appendix.
2. Pool A results depend on a 2022-era catalogue. Recommend re-running with the
   2024 Mendeley catalogue (zhtvkny53n) if it can be obtained this week;
   otherwise report coverage as a limitation.

## Caveats (write these into the thesis limitations)

* Prescriptions are simulated from audit-matched drug counts, not transcribed
  pages. The 200-page set is wired up (`src/recognize.py`) for real Stage R.
* The visual confusion prior is hand-specified until replaced by one estimated
  from real recogniser output (`python -m src.recognize score`).
* 8 gold brands disagree with the catalogue's generic
  (`tables/gold_vs_catalogue_disagreements.csv`). Most are vitamin/mineral
  parsing; Ultrafen (gold: fenofibrate, catalogue: diclofenac) and Bexitrol
  (catalogue lists salmeterol only) must be checked by hand.
* 49 gold brands are absent from the catalogue
  (`tables/gold_brands_missing_from_catalogue.csv`); check each on medex.com.bd
  to separate "newer brand" from "gold-list error".

## Finding 5: a real recogniser (Gemini, 600 readings, completed 2026-12-10)

Model `gemini-3.5-flash-lite`, zero-shot, prompt `prompts/vlm_crop.txt`, on 600
randomly sampled RxHandBD crops whose label is a catalogue brand (first 464 read
on 2026-12-09, last 136 on 2026-12-10). Files: `results/recognition/`,
`results/tables/real_readings_*`, `gemini_operating_point.csv`.

| Measure | Value |
|---|---|
| Names read exactly right | 61.8% |
| Character error rate (corpus) | 14.3% |
| Edit mix (sub / del / ins) | 66% / 21% / 14% (prior 65 / 20 / 15) |

Real readings through Stage N: 71.3% resolve to the correct generic, 22.3% are
dropped, 6.3% become a different real drug. Of the 229 misread names the
normaliser repaired 25%, dropped 59% and turned 17% into another drug; 74% of
those substitutions change therapeutic system. Examples: Ecosprin (aspirin) ->
"Esopirin" -> esomeprazole; Iracet (levetiracetam) -> "Iracef" -> cefradine;
Barbit (phenobarbitone) -> "darbit" -> irbesartan; Rolac (ketorolac) -> "Relac"
-> lactulose.

Safety screen at Gemini's CER with Gemini's error model (10 reps):

| Pool | SWR | DDI precision | Major-DDI recall |
|---|---|---|---|
| A (common brands) | 0.226 | 0.630 | 0.294 |
| B (catalogue brands) | 0.484 | 0.937 | 0.469 |

Simulation check: pool B predicts 67.8% of names resolve correctly; real
readings gave 71.3%.

## Finding 6: prescriptions read with real Gemini errors (`python -m src.real_rx`)

500 audit-sized prescriptions x 10 reps from the 191 brands in the run; every
drug replaced by one of Gemini's real readings of that brand.

| Measure | Mean (SD) |
|---|---|
| Names misread / dropped / another drug | 39.2% / 24.0% / 7.0% |
| DDI recall | 0.432 (0.022) |
| DDI precision | 0.836 (0.045) |
| Severity-weighted recall | 0.436 (0.026) |
| Major-DDI recall | 0.427 (0.075) |

Missed major pairs include aspirin + ketorolac and clopidogrel +
esomeprazole/omeprazole; false major alerts include dexamethasone +
lomefloxacin (Flamex read "Plumex" -> a lomefloxacin brand).

## Finding 7: a safety-aware normaliser (`src.safe_norm_eval`, `src.safe_norm_heldout`)

`SafeNormalizer` keeps exact matches and flags a fuzzy match for the pharmacist
when the reading has <= 5 letters, a brand from another therapeutic system
scores within 0.04 of the best, or the score is < 0.86 with other candidates.

All 600 readings:

| | Plain 0.85 | Plain 0.90 | Safety-aware |
|---|---|---|---|
| Correct, automatic | 71.3% | 67.7% | 69.7% |
| Wrong drug (silent) | 6.3% | 3.0% | 2.7% |
| Flagged | 22.3% | 29.3% | 27.7% |

Clean test (settings frozen on the first 464, tested on the last 136):
wrong-drug 5 -> 1 (3.7% -> 0.7%, difference -3.0 points, 95% CI -5.9 to -0.7);
correct 85 -> 83 (`safe_norm_clean_test.json`). Brand-split check on all 600
(200 splits): wrong 6.4% -> 3.3% (-3.1, CI -5.5 to -1.2), correct -2.1 points;
versus a tuned plain threshold +2.1 correct (CI -0.4 to +4.9, not clear).
Floor: 1.0% of readings spell another real brand exactly.
Prescription level: false-alert share 16.4% -> 11.8% (precision 0.836 -> 0.882);
SWR 0.436 -> 0.405 because flagged drugs wait for the pharmacist.

## Finding 8: robustness (`python -m src.robustness`)

Prescription-level bootstrap (1,000 resamples, one repetition) for SWR:

| Pool | Setting | SWR (95% CI) |
|---|---|---|
| A | CER 0% | 0.506 (0.446-0.572) |
| A | CER 5% | 0.433 (0.373-0.492) |
| A | CER 10% | 0.288 (0.239-0.345) |
| A | Gemini CER, Gemini errors | 0.224 (0.175-0.273) |
| B | CER 5% | 0.832 (0.797-0.868) |
| B | CER 10% | 0.608 (0.564-0.653) |
| B | Gemini CER, Gemini errors | 0.467 (0.420-0.511) |

Counting DDInter "Unknown" pairs changes SWR by at most 0.03 (pool A) and
0.008 (pool B), so excluding them drives no conclusion.

## Finding 9 (in progress): real prescription pages (`src/page_readings.py`)

The 200-page set has 1,086 boxed names; 69 (6.4%) are orders rather than
medicines (diet, fluid rates, suction). Of the 1,017 medicine names, the second
reader (Claude, `results/recognition/claude_pages_chat.csv`) marked 302 (30%)
as uncertain, and 688 (68%) of its readings reach a generic through Stage N
(retrying without dosage-form words and with the first word).

Two gaps seen only on real pages:
- 86 names (8.5%) are written as generics, mostly inpatient orders (ceftriaxone
  x18, omeprazole x14); brand-only Stage N loses 34 of them.
- Recurring brands missing from the catalogue: Pantonix, Moxaclav, Osartil,
  Remmo, Ceftron.

Gemini page run stopped at 498 of 1,086 boxes (84 pages, 438 medicine names).
Agreement with the second reader on those 438 (not accuracy): same name after
removing strength 68.7%; Stage N reaches a generic for 67.4% (Gemini) and 75.8%
(second reader); where both do (289), same generic 95.8%; 12 names (4.2%) give
different real drugs (e.g. Zimax azithromycin vs Timax esomeprazole, Iracet
levetiracetam vs Irocef cefradine).

Pending: rest of the Gemini run, the blind human reference reading, and scoring
with `python -m src.page_readings score`. Informal check on 30 labelled RxHandBD
crops: Claude 76.7% exact (CER 5.7%), Gemini 60.0% (10.9%) on the same crops
(`claude_rxhandbd_selftest30.csv`); too small to report as a result.

## Finding 10: pharmacist review, final answers 2026-12-14

Source: `data/validation/pharmacist_answers_final_2026-12-14.csv` (one reviewer, anonymised).
The physician could not take part.
- Part A, 43 pages / 241 medicine names: 235 confirmed, 3 corrected, 3 unclear.
  These form the verified reference for the real pages (237 names).
- Part B, all 36 real misreads: a human could plausibly make 12 (33%). Harm for 10:
  typical 1 x7, 2 x2, 0 x1; worst case (9) 4 x4, 3 x2, 2 x2, 0 x1. All 5
  class-changing substitutions scored 3-4 worst case vs 1 of 4 same-use.
- Part C, 10 of 53 simulated misreads: all human-plausible; typical 2 x7, 1 x2, NA x1;
  worst 3 x4, 2 x5.
- Part D, 20 of 128 brands: 16 on market, 4 unsure; generic confirmed 10, unsure 1, queried 2.
- Part E, 34 of 40 Unknown pairs: none clinically relevant.
- Page 7 interactions vs DDInter: agree on itraconazole + esomeprazole; DDInter has no
  entry for itraconazole + hydroxyzine (his Major) or azithromycin + hydroxyzine; DDInter
  adds itraconazole + albendazole and 3 alerts from a ketoconazole shampoo.
- Harm entered for correctly read names is ignored.

## Finding 11: improved normaliser v2 (`python -m src.norm_v2_eval`)

`src/normalize_v2.py`: safety-aware rules + strength/form/"?" cleaning, generic-name and
abbreviation lookup, first word accepted only as an exact brand of > 3 letters.
Outputs: `tables/norm_v2_summary.json`, `pages_verified_reference.csv`,
`pages_gemini_vs_reference.csv`.

| Gemini readings | Plain | Safety-aware | v2 |
|---|---|---|---|
| RxHandBD 600: correct / wrong / flagged | 71.3 / 6.3 / 22.3 | 69.7 / 2.7 / 27.7 | 69.8 / 2.8 / 27.3 |
| RxHandBD last 136: correct / wrong | 62.5 / 3.7 | 61.0 / 0.7 | 61.0 / 0.7 |
| Verified real pages, 175 names: correct / wrong / flagged | 74.9 / 2.9 / 22.3 | | 80.0 / 1.1 / 18.9 |

Gemini on verified pages: 74.9% exact, CER 9.2% (39 pages). Verified names reaching a
generic: plain page normaliser 75.5% (includes 5 wrong: Empa -> esomeprazole; Empa is
empagliflozin), v2 77.6%; 53 names (22.4%) unmappable (catalogue gaps, IV fluids).
Of the 12 Gemini/Claude disagreements, 5 lie on verified pages; Gemini wrong in all 5.

Screen on 39 real prescriptions (45 reference alerts, 11 Major, reference = verified
names through v2): verified names + plain N recall 0.911, precision 0.932, SWR 0.935;
Gemini + plain N 0.689 / 0.886 / 0.739, Major 11/11; Gemini + v2 0.733 / 0.971 / 0.739,
Major 9/11 (the 2 others rest on flagged readings "Ivoprex", "Roke 10").

## Finding 12 (2026-12-15): KT/KCl fix, updated real-page numbers

`src/normalize_v2.py` now flags a line written as alternatives ("KT/KCl") when its parts
name different drugs (here ketorolac and potassium chloride) instead of resolving it to
the first part's brand. New test: `tests/test_normalize_v2.py::test_slash_parts_naming_different_drugs_are_flagged`
(38 tests pass). Rerun: `python -m src.norm_v2_eval`. These numbers replace Finding 11's
real-page rows; the RxHandBD rows are unchanged.

| Real pages | Plain N | v2 |
|---|---|---|
| Gemini on verified names (173): correct / wrong / flagged | 75.1 / 2.9 / 22.0 | 79.8 / 1.2 / 19.1 |

Gemini on verified pages: 74.6% exact, CER 9.3% (mappable names only). Verified names
reaching a generic: plain 75.5%, v2 76.8%; 55 unmappable (incl. the two KT/KCl lines).

Screen on 39 real prescriptions (44 reference alerts, 11 Major):

| Names | Precision | Recall | F1 | SWR | Major |
|---|---|---|---|---|---|
| Verified names, plain N | 0.932 | 0.932 | 0.932 | 0.956 | 11/11 |
| Gemini, plain N | 0.886 | 0.705 | 0.785 | 0.756 | 11/11 |
| Gemini, v2 | 0.970 | 0.727 | 0.831 | 0.733 | 9/11 |

Caveat: the reference generics are mapped with v2 and v2's rules were written after
inspecting real-page readings, so the v2 row is exploratory.

## Finding 13 (2026-12-15): look-alike brands in the catalogue (`python -m src.lookalike_catalogue`)

All pairs of the 11,999 catalogue brands compared with `fuzz.ratio` (the plain
normaliser's similarity). 3,215 pairs score >= 0.85; 1,453 are different drugs (generic
text with salt words removed differs) and 810 are different therapeutic systems.
2,206 brands (18.4%) have a different-drug look-alike; 1,298 (10.8%) one from a
different system. Examples: Anzitor (atorvastatin) / Azitor (azithromycin) 0.92;
Daomin (metformin) / Domin (domperidone) 0.91; Comet (metformin) / Omet (omeprazole) 0.89;
Zimax (azithromycin) / Imax (esomeprazole) 0.89. Outputs: `tables/lookalike_pairs.csv`,
`tables/lookalike_summary.json`.

## Finding 14 (2026-12-18): statistics for thesis v10.4 (`python -m src.thesis_stats`)

No new reader runs; everything is computed from existing results. Output:
`tables/thesis_stats.json`.

- Propagation slope (least squares over the 12 error levels, SWR in points against achieved
  CER in %): pool B visual -3.92 (SE 0.05, 95% CI -4.03 to -3.80, R^2 0.998; a quadratic
  does not fit better); uniform -3.91; Gemini-measured -3.95. Pool A visual -1.94
  (CI -2.04 to -1.83), slightly curved.
- Safety-aware vs plain (0.85) normaliser, paired wrong-drug outcomes on the same Gemini
  readings: held-out 136: wrong under plain only 4, safe only 0, both 1, exact McNemar
  p = 0.125 (not significant); all 600 (includes tuning readings): 22 / 0 / 16, p < 0.001.
  The percentile bootstrap interval excludes zero only because the four discordant
  readings all point one way; the exact test is the one to report.
- Gemini on all verified page names it read (224 names, 40 pages): 73.7% exact, CER 9.4%;
  on the 51 names v2 cannot map: 70.6% exact, CER 9.6%. Screening pages: 39 pages, 223
  verified names, 221 read by Gemini, 173 mapped by v2. One of the 39 pages (R_075) is
  printed; without it, 160 names, 75.0% exact, CER 9.3%.
- Reference sensitivity on the 39 real prescriptions. Main reference (verified names
  mapped with v2, 44 alerts, 11 Major): Gemini + plain SWR 0.756 (P 0.886, R 0.705, 11/11
  Major); Gemini + v2 SWR 0.733 (P 0.970, R 0.727, 9/11). Reference mapped with the plain
  normaliser (44 alerts, 14 Major): Gemini + plain SWR 0.811 (P 0.971, R 0.773, 14/14);
  Gemini + v2 SWR 0.653 (P 0.879, R 0.659, 9/14). Each normaliser looks better against the
  reference it built, so the v2-vs-plain comparison on real pages is not settled; it needs
  generics assigned by a pharmacist independently of any normaliser.
- Page dataset composition (inspecting the crops of every page): at least 15 pages fully
  printed (R_020, R_075, R_087, R_119, R_134-R_138, R_140, R_141, R_153, R_154, R_156,
  R_182) and 4 mixed (R_105, R_169, R_198, R_199). Verified pages include two printed
  pages (R_075, R_087).
