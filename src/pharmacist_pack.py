"""Build the pharmacist validation package in docs/pharmacist/.

    python -m src.harm            # makes 02_misread_risk_review.csv
    python -m src.pharmacist_pack # makes the other sheets

Sheets (all CSV, open in Excel / Google Sheets):
  01_brand_verification.csv     128 gold brands: is the generic right? is it on sale?
  02_misread_risk_review.csv    pipeline misreads: how harmful would dispensing it be?
  03_rx_annotation.csv          100 of the 200 de-identified pages: drugs as written
  04_rx_interactions.csv        same 100 pages: interactions the pharmacist identifies
  05_unknown_pairs_review.csv   DDInter "Unknown"-severity pairs: clinically relevant?
"""

from __future__ import annotations

import itertools
import os

import numpy as np
import pandas as pd

from src.build_catalogue import load_ddinter_names
from src.catalogue import clean_name
from src.generic_names import to_ddinter_components

OUT = "docs/pharmacist"


def brand_sheet() -> None:
    names = load_ddinter_names("data/processed/ddinter_cleaned.csv")
    gold = pd.read_csv("data/processed/gold_brands.csv")
    cat = pd.read_csv("data/processed/catalogue_bd.csv", keep_default_na=False)
    cat_gen = cat.groupby("brand_clean")["generic_raw"].agg(
        lambda s: " | ".join(sorted(set(s))))
    rows = []
    for b, g in zip(gold.brand, gold.generic):
        q = clean_name(b)
        in_cat = q in cat_gen.index
        flag = "MISSING_FROM_CATALOGUE" if not in_cat else ""
        if in_cat:
            ours = set(to_ddinter_components(g, names)[0])
            theirs = set(to_ddinter_components(cat_gen[q].split(" | ")[0], names)[0])
            if ours != theirs:
                flag = "GENERIC_DISAGREES"
        rows.append({"brand": b, "our_generic": g,
                     "catalogue_generic": cat_gen.get(q, ""), "check_first": flag,
                     "correct_generic": "", "on_market_in_BD_Y_N": "",
                     "manufacturer": "", "pharmacist_notes": ""})
    df = pd.DataFrame(rows)
    df["_o"] = df.check_first.map({"GENERIC_DISAGREES": 0, "MISSING_FROM_CATALOGUE": 1, "": 2})
    df.sort_values(["_o", "brand"]).drop(columns="_o").to_csv(
        f"{OUT}/01_brand_verification.csv", index=False)


def rx_sheets(n: int = 100, seed: int = 42) -> None:
    pages = np.sort(np.random.default_rng(seed).choice(np.arange(1, 201), n, replace=False))
    rows = []
    for p in pages:
        for pos in range(1, 9):
            rows.append({"rx_id": f"R_{p:03d}", "image_file": f"images/{p}.*",
                         "position": pos, "as_written": "", "brand": "",
                         "generic": "", "strength": "", "form": "",
                         "legibility_1to3": "", "notes": ""})
    pd.DataFrame(rows).to_csv(f"{OUT}/03_rx_annotation.csv", index=False)
    pd.DataFrame([{"rx_id": f"R_{p:03d}", "drug_a": "", "drug_b": "",
                   "severity_major_moderate_minor": "", "reference_used": "",
                   "clinically_relevant_Y_N": "", "notes": ""} for p in pages]
                 ).to_csv(f"{OUT}/04_rx_interactions.csv", index=False)


def unknown_sheet(k: int = 40, seed: int = 42) -> None:
    from src.ddi import load_ddi
    lk = load_ddi("data/processed/ddinter_cleaned.csv", include_unknown=True)
    d = pd.read_csv("data/processed/rx_drugs.csv", keep_default_na=False)
    gens = sorted({g for s in d[d.rx_id.str.startswith("A_")].gold_generic
                   for g in s.split(" + ") if g})
    unk = [(a, b) for a, b in itertools.combinations(gens, 2)
           if lk.get((min(a, b), max(a, b))) == "unknown"]
    idx = np.random.default_rng(seed).choice(len(unk), min(k, len(unk)), replace=False)
    pd.DataFrame([{"drug_a": unk[i][0], "drug_b": unk[i][1],
                   "clinically_relevant_Y_N": "", "your_severity": "",
                   "pharmacist_notes": ""} for i in sorted(idx)]
                 ).to_csv(f"{OUT}/05_unknown_pairs_review.csv", index=False)


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    brand_sheet()
    rx_sheets()
    unknown_sheet()
    for f in sorted(os.listdir(OUT)):
        print(f, sum(1 for _ in open(os.path.join(OUT, f), encoding="utf-8")) - 1, "rows")


if __name__ == "__main__":
    main()
