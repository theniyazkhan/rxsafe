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
Roughly linear, about 3.5 SWR points lost per 1% CER, with **no safe plateau**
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

Corrupting only dose/form/duration tokens down to 93.7% line character accuracy
leaves SWR unchanged (A 0.506, B 1.000). Corrupting only medicine names to a
*higher* line accuracy of 98.1% cuts SWR to 0.30 (A) / 0.66 (B). Aggregate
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

## Finding 5: a real recogniser (Gemini, measured 2026-12-09)

Model `gemini-3.5-flash-lite`, zero-shot, prompt `prompts/vlm_crop.txt`, on 464 of
600 randomly sampled RxHandBD crops whose label is a catalogue medicine brand
(run stopped at 464; resumable). Files: `results/recognition/gemini_rxhandbd.csv`,
`results/recognition/confusion_gemini.json`, `results/tables/real_readings_*`,
`results/tables/gemini_operating_point.csv`.

| Measure | Value |
|---|---|
| Names read exactly right | 62.7% |
| Character error rate (corpus) | 14.0% |
| Edit mix (sub / del / ins) | 63% / 21% / 16% (hand-set prior was 65 / 20 / 15) |

**Real readings through Stage N** (`python -m src.real_readings`): 73.9% of names
resolve to the correct generic, 19.0% are dropped (no match), 7.1% resolve to a
different real drug. Of the 173 misread names, the normaliser repaired 30%,
dropped 51% and turned 19% into another drug; 76% of those substitutions change
therapeutic system. Examples: Ecosprin (aspirin) read "Esopirin" -> esomeprazole;
Iracet (levetiracetam) read "Iracef" -> cefradine; Barbit (phenobarbitone) read
"darbit" -> irbesartan; Desolon (oral contraceptive) read "Denolon" ->
triamcinolone; Flugal (fluconazole) read "Fluclox" -> flucloxacillin.

**Safety screen at Gemini's measured CER** (Gemini confusion model, 10 reps):

| Pool | SWR | DDI recall | DDI precision | Major-DDI recall | Antimicrobial presence |
|---|---|---|---|---|---|
| A (common brands) | 0.230 | 0.233 | 0.628 | 0.250 | 0.599 |
| B (catalogue brands) | 0.508 | 0.508 | 0.939 | 0.468 | 0.820 |

**Validation of the simulation:** with the measured error model, pool B predicts
69.4% of names resolve correctly; Gemini's real readings resolved 73.9%. The
Gemini-pattern curve lies on the visual and uniform curves (Fig. 1), so the
propagation result does not depend on the injection model.

Headline: a current general-purpose VLM reading Bangladeshi handwritten medicine
names would let a downstream interaction screen catch about half of the
severity-weighted interactions for catalogue brands, and under a quarter for
common real-world brands.

## Finding 6: prescriptions read with real Gemini errors (`python -m src.real_rx`)

No simulated errors: 500 audit-sized prescriptions per repetition (10 reps) drawn
from the 144 brands in the Gemini run; every drug is replaced by one of Gemini's
actual readings of that brand, then normalised and screened against DDInter.

| Measure | Mean (SD) |
|---|---|
| Names misread / dropped / turned into another drug | 39.5% / 21.1% / 7.8% |
| DDI recall | 0.468 (0.025) |
| DDI precision | 0.822 (0.028) |
| Severity-weighted recall | 0.480 (0.023) |
| Major-DDI recall | 0.585 (0.055) |

Real errors give the same answer as the simulation at Gemini's CER (pool B SWR
0.508). Missed major pairs include clopidogrel + esomeprazole/omeprazole (a
well-known interaction); 18% of the alerts raised are false, some major (e.g.
irbesartan + potassium bicarbonate, created when Barbit was read as an
irbesartan brand). Tables: `results/tables/real_rx_*`.

## Finding 7: a safety-aware normaliser (`python -m src.safe_norm_eval`, `src.safe_norm_heldout`)

Plain fuzzy matching auto-accepts the closest brand above 0.85. The safety-aware
normaliser (`SafeNormalizer`) still accepts exact matches, but flags a fuzzy
match for the pharmacist when the query is short (<= 5 letters), when another
brand of a different therapeutic system scores within 0.04 of the best, or when
the score is below 0.86 and other candidates exist.

On Gemini's 464 real readings:

| | Plain 0.85 | Plain 0.90 | Safety-aware |
|---|---|---|---|
| Correct, automatic | 73.9% | 69.2% | 72.2% |
| Wrong drug (silent) | 7.1% | 3.2% | 3.2% |
| Flagged for pharmacist | 19.0% | 27.6% | 24.6% |

Held-out check (tuned on half of the brands, tested on the other half, 200
splits): wrong-drug rate 7.4% -> 3.8% (difference -3.6 points, 95% interval
-6.6 to -1.3) for a 2.6-point loss of correct automatic matches. Against a
plain threshold tuned the same way, the safety-aware rules keep 2.7 points more
correct matches, but that interval includes zero (-1.2 to +6.0); the 136
unread crops are a clean test set for it. 1.1% of readings are another real
brand spelled exactly; no name-level rule can catch these (floor in Fig. 5).

Prescriptions from real readings: false-alert share falls from 17.8% to 13.5%
(precision 0.822 -> 0.865); severity-weighted recall falls from 0.480 to 0.449
because flagged drugs wait for the pharmacist instead of being screened.

## Finding 8: robustness (`python -m src.robustness`)

Prescription-level bootstrap (1,000 resamples of the 500 prescriptions, one
repetition) for severity-weighted recall:

| Pool | Setting | SWR (95% CI) |
|---|---|---|
| A | CER 0% | 0.506 (0.446-0.572) |
| A | CER 5% | 0.433 (0.373-0.492) |
| A | CER 10% | 0.288 (0.239-0.345) |
| A | Gemini CER, Gemini errors | 0.212 (0.169-0.261) |
| B | CER 5% | 0.832 (0.797-0.868) |
| B | CER 10% | 0.608 (0.564-0.653) |
| B | Gemini CER, Gemini errors | 0.505 (0.463-0.545) |

Counting DDInter "Unknown" pairs as alerts (weight 1) changes SWR by at most
0.03 (pool A) and 0.008 (pool B) at any CER tested, so excluding them does not
drive any conclusion (`unknown_sensitivity.csv`).
