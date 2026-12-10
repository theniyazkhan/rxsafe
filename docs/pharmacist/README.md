# Pharmacist validation package (RxSafe thesis)

Thank you for helping. This study measures how misreading a handwritten medicine
name (by software or by a person) changes which drug a patient would receive, and
which drug-drug interaction warnings would be missed. No patient data is involved:
the prescription images are a public, de-identified research dataset.

Please work through the sheets **in this order**. Sheets 1, 6, 2 and 5 matter most;
if time is short, do sheet 3 and 4 for the first 30 pages only.

| # | Sheet | Rows | Time | What we need |
|---|---|---|---|---|
| 1 | `01_brand_verification.csv` | 128 brands | ~60 min | Is our generic correct? Is the brand on sale in Bangladesh? Start with the rows marked `GENERIC_DISAGREES` and `MISSING_FROM_CATALOGUE`. |
| 6 | `06_gemini_misread_review_v2.csv` | 36 pairs | ~40 min | Real misreads by the AI reader (Gemini): the written brand was read as another real brand. Rate the harm as for sheet 2. |
| 2 | `02_misread_risk_review_v2.csv` | 53 pairs | ~60 min | Simulated misreads: if the pharmacy gave the *resolved* drug instead of the *intended* one, how harmful would it be? |
| 5 | `05_unknown_pairs_review.csv` | 40 pairs | ~20 min | Our database marks these pairs "severity unknown". Is any of them clinically relevant? |
| 3 | `03_rx_annotation.csv` | 100 pages | ~4 h | Read each prescription and list the medicines exactly as written plus the generic. |
| 4 | `04_rx_interactions.csv` | 100 pages | ~2 h | For the same pages, the interactions you would flag, with severity and the reference used. |

Please do sheets 3 and 4 **on your own**, without looking at any software output.
That keeps your reading independent of ours.

## Sheets 2 and 6: the patient behind each swap

The software reads one handwritten word at a time. The handwriting dataset is a set
of single-word images with no patient, diagnosis or source page attached, so we
cannot show you the real prescription a misread came from. Instead each row gives:

- `intended_used_for` / `dispensed_used_for`: what each drug is normally used for
  (from the Bangladeshi medicine database).
- `example_prescription`: the full medicine list of a simulated prescription
  (sized to match Bangladeshi prescription audits) on which this swap happened.
  The swapped medicine is shown in [brackets] as `[Intended READ AS Wrong]`. No real
  patient is behind it. In sheet 6 only 9 of 36 rows have one; for the rest, rate
  the swap on its own.

**This is a rating of potential severity, not of actual harm to a patient.** It
follows the idea of Dean and Barber (1999), whose validated method scores how
serious a medication error *could* be without knowing the patient's history or
outcome. Patient-level tools such as WHO-UMC causality assessment need a real case
and do not apply here. Judge from the two drugs' pharmacology (including
pharmacokinetics) and the other medicines shown. If you truly cannot judge a row,
write `NA` and say why in `pharmacist_notes`.

Please rate as follows:

- `harm_if_dispensed_0to4`: a **typical patient** who would be prescribed the
  intended drug for its usual use, taking the other medicines shown.
- `harm_worst_case_0to4`: the **worst plausible patient** for that prescription
  (for example elderly, pregnant, renal or hepatic impairment). Leave it empty if it
  is the same as the typical score.
- `patient_factors`: who would be at more or less risk, in a few words (for example
  "worse in pregnancy", "little extra harm in palliative cancer care").

## Sheets 2 and 6: how to rate harm (`harm_if_dispensed_0to4`)

Assume the patient takes the wrongly dispensed drug at a usual dose for the
prescribed duration, *instead of* the intended drug, together with the other
drugs on the same prescription (sheet 2 shows examples in `example_added` / `example_lost`;
sheet 6 has no prescription context, so rate the swap itself).

| Score | Meaning |
|---|---|
| 0 | No meaningful harm |
| 1 | Minor: discomfort, no treatment needed |
| 2 | Moderate: needs monitoring or a change of treatment |
| 3 | Serious: likely hospitalisation, or loss of control of a serious condition |
| 4 | Potentially life-threatening |

`harm_type`: one or more of `omission` (intended therapy not given),
`wrong_drug_effect`, `new_interaction`, `overdose`, `allergy_risk`, `other`.

`plausible_human_misread_Y_N`: could a pharmacy counter staff member realistically
misread the handwritten intended name as the resolved brand?

## Sheet 3: columns

- `as_written`: the letters you see, even if misspelt
- `brand` / `generic`: what you believe was intended
- `legibility_1to3`: 1 = clear, 2 = readable with effort, 3 = guessed
- Add rows if a page has more than 8 medicines; leave unused rows empty.

## Images for sheets 3 and 4

Pages (file numbers in the `images/` folder of the dataset):
7, 9, 10, 11, 13, 16, 19, 22, 23, 24, 25, 28, 30, 33, 39, 41, 46, 48, 52, 55, 56,
57, 58, 59, 60, 61, 63, 66, 68, 71, 72, 75, 76, 78, 79, 80, 81, 82, 83, 84, 86,
87, 89, 92, 98, 100, 101, 102, 105, 106, 107, 108, 110, 115, 116, 117, 118, 119,
120, 121, 122, 127, 131, 133, 136, 137, 138, 142, 144, 145, 146, 149, 151, 152,
154, 155, 159, 160, 162, 163, 165, 166, 167, 169, 171, 174, 175, 176, 177, 179,
180, 182, 183, 185, 188, 190, 191, 193, 194, 195

## Credit

You will be acknowledged by name in the thesis (tell us if you prefer not to be),
and listed as annotator in the dataset description.

Name: ____________________  Qualification / registration: ____________________

Date completed: ____________
