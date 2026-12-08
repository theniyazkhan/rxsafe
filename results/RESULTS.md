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
