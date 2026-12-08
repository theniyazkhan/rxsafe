"""DDInter drug-drug interaction lookup engine with INN/USAN synonym normalization."""

from __future__ import annotations

import os
from typing import Any

import pandas as pd

# Canonical mapping from British/INN/Bangladeshi generic names to DDInter names
GENERIC_SYNONYMS: dict[str, str] = {
    "paracetamol": "acetaminophen",
    "aluminium hydroxide": "aluminum hydroxide",
    "glibenclamide": "glyburide",
    "cephradine": "cefradine",
    "vitamin d3": "cholecalciferol",
    "frusemide": "furosemide",
    "aciclovir": "acyclovir",
    "amoxycillin": "amoxicillin",
    "cefalexin": "cephalexin",
    "albuterol": "salbutamol",
    "clavulanate": "clavulanic acid",
}


def canonicalize_generic(
    drug: Any, synonyms: dict[str, str] | None = None
) -> str:
    """Normalize a generic drug name and map known INN/USAN synonyms to DDInter form."""
    if not isinstance(drug, str):
        return ""
    cleaned = " ".join(drug.strip().lower().split())
    if not cleaned:
        return ""
    syn_map = GENERIC_SYNONYMS if synonyms is None else synonyms
    return syn_map.get(cleaned, cleaned)


def _make_pair(
    drug_a: Any,
    drug_b: Any,
    synonyms: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Canonicalize and sort a pair of drug names for bidirectional O(1) lookup."""
    a = canonicalize_generic(drug_a, synonyms=synonyms)
    b = canonicalize_generic(drug_b, synonyms=synonyms)
    return min(a, b), max(a, b)


def load_ddi(
    path: str,
    include_unknown: bool = True,
    synonyms: dict[str, str] | None = None,
) -> dict[tuple[str, str], str]:
    """Load a DDInter CSV into an unordered pair -> lowercase severity dictionary."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"DDInter dataset not found: '{path}'")

    df = pd.read_csv(path)
    col_a = "Drug_A_clean" if "Drug_A_clean" in df.columns else "Drug_A"
    col_b = "Drug_B_clean" if "Drug_B_clean" in df.columns else "Drug_B"
    if col_a not in df.columns or col_b not in df.columns or "Level" not in df.columns:
        raise ValueError(
            f"DDInter CSV missing required columns. Available: {list(df.columns)}"
        )

    lookup: dict[tuple[str, str], str] = {}
    for drug_a, drug_b, level in zip(df[col_a], df[col_b], df["Level"]):
        severity = str(level).strip().lower()
        if not include_unknown and severity == "unknown":
            continue
        pair = _make_pair(drug_a, drug_b, synonyms=synonyms)
        if not pair[0] or not pair[1] or pair[0] == pair[1]:
            continue
        lookup[pair] = severity

    return lookup


def get_interaction(
    drug_a: Any,
    drug_b: Any,
    lookup: dict[tuple[str, str], str],
    include_unknown: bool = True,
    synonyms: dict[str, str] | None = None,
) -> str | None:
    """Return interaction severity string or None if absent or excluded."""
    a = canonicalize_generic(drug_a, synonyms=synonyms)
    b = canonicalize_generic(drug_b, synonyms=synonyms)
    if not a or not b or a == b:
        return None
    pair = (min(a, b), max(a, b))
    severity = lookup.get(pair)
    if severity is None:
        return None
    if not include_unknown and severity == "unknown":
        return None
    return severity


if __name__ == "__main__":
    dataset_path = "data/processed/ddinter_cleaned.csv"
    print(f"Loading lookup dictionary from {dataset_path}...")
    ddi_lookup = load_ddi(dataset_path)
    print(f"Loaded {len(ddi_lookup):,} unique interaction pairs.")

    test_a, test_b = "Paracetamol", "Tramadol"
    res = get_interaction(test_a, test_b, ddi_lookup)
    print(f"Test Interaction ({test_a} + {test_b}): {res}")
