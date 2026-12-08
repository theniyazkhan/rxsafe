# Evidence that misread medicine names harm patients

Use in Chapter 1 (motivation) and Chapter 5 (discussion). Open every source and
check the wording before citing it.

## How the argument is built

1. Documented cases show the mechanism: a human misreads a handwritten name,
   a different real drug is dispensed, and the patient is harmed or dies.
2. Our pipeline shows the same mechanism happens in software: character errors
   resolve to a different real brand (`results/tables/harm_substitutions_*.csv`).
3. The pharmacist rates how harmful each machine-made substitution would be if
   dispensed (`docs/pharmacist/02_misread_risk_review.csv`).

Claim this: misreads by software produce the same kind of substitution that has
caused documented harm when made by people. Do **not** claim that any OCR system
has caused a specific injury or death; there is no such record.

## Documented cases

| Case | What happened | Source |
|---|---|---|
| Isordil -> Plendil, Texas, 1995 (verdict 1999) | Illegible prescription for Isordil 20 mg every 6 h; pharmacist dispensed Plendil (felodipine) at that dose; 42-year-old patient died; $450,000 judgment split between doctor and pharmacist | Charatan F. West J Med 2000;172(2):80. doi:10.1136/ewjm.172.2.80 https://pmc.ncbi.nlm.nih.gov/articles/PMC1070756 |
| Coumadin -> Famodin, Turkey, 2005 | Discharged patient given Famodin (famotidine) instead of Coumadin (warfarin) from a misread prescription; missed anticoagulation; patient died | Case report, HNHJ 50(1):47-51 https://pdf.journalagent.com/hnhjournal/pdfs/HNHJ_50_1_47_51.pdf |
| Tramadol -> Trandate, New Zealand | Pharmacist misread handwritten "tramadol" as Trandate (labetalol) | NZ Health and Disability Commissioner 04HDC11276 https://www.hdc.org.nz/media/0ojhmgce/04hdc11276casenote.pdf |
| BSMMU, Dhaka (reported) | A patient reportedly died after an anaesthetic was given instead of an antihistamine from a misread prescription (statement quoted in a newspaper; not a formal record) | Dhaka Tribune, 2019 https://www.dhakatribune.com/bangladesh/nation/179662/illegible-prescriptions-continue-despite-high |
| Inderal / Incidal (Bangladesh example) | Antihypertensive vs anti-allergic brand pair cited as a local confusion risk | The Daily Star, 2017 https://www.thedailystar.net/frontpage/prescription-usual-1368460 |

## Bangladesh policy context

- High Court order, 9 January 2017: doctors must write prescriptions legibly in
  block letters or print them (writ by Human Rights and Peace for Bangladesh).
  https://www.thedailystar.net/node/1342969
- BMDC circular followed in February 2017. https://www.thedailystar.net/frontpage/prescription-usual-1368460
- Non-compliance reported in 2019. https://www.dhakatribune.com/bangladesh/nation/179662/illegible-prescriptions-continue-despite-high

## Look-alike / sound-alike (LASA) background

- WHO (2023) Medication Safety for Look-alike, Sound-alike Medicines. ISBN 9789240058897.
  https://www.who.int/publications/i/item/9789240058897
- Bryan R et al. The problem of look-alike, sound-alike name errors: drivers and
  solutions. Br J Clin Pharmacol 2021;87(2):386-394. doi:10.1111/bcp.14285
  (LASA = 6.2-14.7% of medication error events.) Check author list before citing.
- Bryan R et al. Patient safety in medication nomenclature. PLoS One 2015.
  doi:10.1371/journal.pone.0145431 (up to one in four medication errors).

## Matching examples from our pipeline (pool B and A, visual-confusion injection)

From `docs/pharmacist/02_misread_risk_review.csv`; frequencies are counts across
10 repetitions x 2 CER levels, so report them as examples, not rates.

| Intended (generic) | Misread as | Resolved to (generic) | Why it matters |
|---|---|---|---|
| Anzitor (atorvastatin) | Arzitor | Azitor (azithromycin) | Statin replaced by an antibiotic |
| Comet (metformin) | domet | Omet (omeprazole) | Diabetic therapy omitted |
| Securin (gliclazide) | Securinv | Secrin (glimepiride) | Adds a **major** interaction with ciprofloxacin in that prescription |
| Xpa (paracetamol) | kpa | Kpam (bromazepam) | Analgesic replaced by a benzodiazepine |
| Atizin (cetirizine) | Atizn | Atin (atenolol) | Antihistamine replaced by a beta-blocker |
| Ometid (omeprazole) | Ometic | Olmetic (olmesartan) | Antacid replaced by an antihypertensive |
| Mefen (mefenamic acid), clean name | (read correctly) | Metfen (metformin) | Normalisation error: brand missing from catalogue, fuzzy match picks metformin |

Rates (`results/tables/harm_summary.csv`, pool B): 72-76% of substitutions
switch therapeutic class, and 4.3-5.1% add a major interaction with another drug
on the same prescription.
