"""Look-alike brands in the Bangladeshi catalogue.

Compares every pair of catalogue brands with the same similarity the plain
normaliser uses (RapidFuzz ``fuzz.ratio`` on cleaned brand names) and counts the
pairs at or above the normaliser's threshold (0.85) whose brands are different
drugs. Two brands are the same drug when their generic text, with salt and form
words removed, has the same set of words; a pair is a different therapeutic
system when the catalogue's ``system_class`` differs.

Writes:
  results/tables/lookalike_pairs.csv     every pair >= threshold with a different drug
  results/tables/lookalike_summary.json  counts and shares

Run: python -m src.lookalike_catalogue
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

CAT = Path("data/processed/catalogue_bd.csv")
OUT = Path("results/tables")
THRESHOLD = 85  # fuzz.ratio scale, same as the plain normaliser's 0.85

SALT = (r"\b(hydrochloride|dihydrochloride|sodium|potassium|magnesium|calcium|trihydrate|"
        r"dihydrate|monohydrate|bp|usp|inn|methylsulphate|sulphate|sulfate|maleate|besilate|"
        r"besylate|hcl|acetate|tartrate|succinate|citrate)\b")


def drug_key(generic: str) -> str:
    s = re.sub(SALT, "", str(generic).lower())
    return " ".join(sorted(set(re.findall(r"[a-z]+", s))))


def main() -> None:
    cat = pd.read_csv(CAT, keep_default_na=False)
    cat = cat[cat.brand_clean.astype(str).str.len() > 0]
    cat["key"] = cat.generic_raw.map(drug_key)
    g = cat.groupby("brand_clean").agg(brand=("brand", "first"), generic=("generic_raw", "first"),
                                       key=("key", "first"), system=("system_class", "first"))
    names = g.index.astype(str).tolist()
    sim = process.cdist(names, names, scorer=fuzz.ratio, score_cutoff=THRESHOLD,
                        dtype=np.uint8, workers=-1)
    np.fill_diagonal(sim, 0)
    i, j = np.nonzero(sim)
    keep = i < j
    i, j = i[keep], j[keep]
    key, system = g.key.values, g.system.values
    diff_drug = key[i] != key[j]
    diff_system = diff_drug & (system[i] != system[j])

    has_drug = np.zeros(len(names), bool)
    has_drug[i[diff_drug]] = has_drug[j[diff_drug]] = True
    has_system = np.zeros(len(names), bool)
    has_system[i[diff_system]] = has_system[j[diff_system]] = True

    pairs = pd.DataFrame({
        "brand_a": g.brand.values[i[diff_drug]], "generic_a": g.generic.values[i[diff_drug]],
        "system_a": system[i[diff_drug]],
        "brand_b": g.brand.values[j[diff_drug]], "generic_b": g.generic.values[j[diff_drug]],
        "system_b": system[j[diff_drug]],
        "similarity": sim[i[diff_drug], j[diff_drug]] / 100.0,
        "different_system": (system[i[diff_drug]] != system[j[diff_drug]]),
    }).sort_values(["similarity", "brand_a"], ascending=[False, True])
    OUT.mkdir(parents=True, exist_ok=True)
    pairs.to_csv(OUT / "lookalike_pairs.csv", index=False)

    summary = {
        "brands": len(names),
        "threshold": THRESHOLD / 100,
        "pairs_at_threshold": int(len(i)),
        "pairs_different_drug": int(diff_drug.sum()),
        "pairs_different_system": int(diff_system.sum()),
        "brands_with_different_drug_lookalike": int(has_drug.sum()),
        "share_brands_with_different_drug_lookalike": round(float(has_drug.mean()), 4),
        "brands_with_different_system_lookalike": int(has_system.sum()),
        "share_brands_with_different_system_lookalike": round(float(has_system.mean()), 4),
    }
    (OUT / "lookalike_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
