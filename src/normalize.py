"""Brand-to-generic normalization using exact lookup and RapidFuzz similarity."""

from __future__ import annotations

from typing import Any

import pandas as pd
from rapidfuzz import fuzz, process

from src.catalogue import clean_name


def build_index(cat: pd.DataFrame) -> list[str]:
    """Return a deterministic, sorted list of unique cleaned brand names."""
    if cat.empty or "brand_clean" not in cat.columns:
        return []
    brands = {
        str(b).strip()
        for b in cat["brand_clean"].dropna()
        if str(b).strip() != ""
    }
    return sorted(brands)


def build_brand_lookup(cat: pd.DataFrame) -> dict[str, list[str]]:
    """Build an O(1) dictionary mapping each brand_clean to sorted unique generics."""
    if cat.empty:
        return {}
    lookup: dict[str, set[str]] = {}
    for brand, generic in zip(cat["brand_clean"], cat["generic_clean"]):
        if not isinstance(brand, str) or not isinstance(generic, str):
            continue
        b = brand.strip()
        g = generic.strip()
        if not b or not g:
            continue
        lookup.setdefault(b, set()).add(g)
    return {brand: sorted(generics) for brand, generics in sorted(lookup.items())}


def _lookup_generics(
    brand_name: str, cat: pd.DataFrame | dict[str, list[str]]
) -> list[str]:
    """Retrieve sorted, deduplicated generics for a matched brand."""
    if isinstance(cat, dict):
        return list(cat.get(brand_name, []))
    hits = (
        cat.loc[cat["brand_clean"] == brand_name, "generic_clean"]
        .dropna()
        .astype(str)
        .str.strip()
    )
    return sorted({g for g in hits if g})


def normalize_one(
    raw: Any,
    brand_list: list[str],
    cat: pd.DataFrame | dict[str, list[str]],
    threshold: float,
) -> dict[str, Any]:
    """Normalize a single raw brand string to its generic active ingredient(s).

    Returns a dictionary containing:
      - query_clean: cleaned query string
      - matched_brand: matched brand_clean if accepted, else None
      - best_candidate: top-scoring candidate brand_clean (even if abstained), else None
      - matched_generic: sorted unique list of generic_clean if accepted, else None
      - score: similarity score in [0.0, 1.0]
      - abstained: True if query is empty, index is empty, or score < threshold
    """
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold must be between 0.0 and 1.0, got {threshold}")

    q = clean_name(raw)
    if q == "" or not brand_list:
        return {
            "query_clean": q,
            "matched_brand": None,
            "best_candidate": None,
            "matched_generic": None,
            "score": 0.0,
            "abstained": True,
        }

    # Fast deterministic path for exact matches when using a dict lookup
    if isinstance(cat, dict) and q in cat:
        return {
            "query_clean": q,
            "matched_brand": q,
            "best_candidate": q,
            "matched_generic": list(cat[q]),
            "score": 1.0,
            "abstained": False,
        }

    best = process.extractOne(q, brand_list, scorer=fuzz.ratio)
    if best is None:
        return {
            "query_clean": q,
            "matched_brand": None,
            "best_candidate": None,
            "matched_generic": None,
            "score": 0.0,
            "abstained": True,
        }

    name, raw_score, _ = best
    score = float(raw_score) / 100.0
    if score < threshold:
        return {
            "query_clean": q,
            "matched_brand": None,
            "best_candidate": name,
            "matched_generic": None,
            "score": score,
            "abstained": True,
        }

    hits = _lookup_generics(name, cat)
    if not hits:
        return {
            "query_clean": q,
            "matched_brand": None,
            "best_candidate": name,
            "matched_generic": None,
            "score": score,
            "abstained": True,
        }

    return {
        "query_clean": q,
        "matched_brand": name,
        "best_candidate": name,
        "matched_generic": hits,
        "score": score,
        "abstained": False,
    }


class BrandNormalizer:
    """Pre-indexed brand-to-generic normalizer for fast, deterministic batch runs."""

    def __init__(self, expanded_cat: pd.DataFrame, threshold: float = 0.85) -> None:
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"threshold must be between 0.0 and 1.0, got {threshold}")
        self.threshold = float(threshold)
        self.brand_lookup = build_brand_lookup(expanded_cat)
        self.brand_list = sorted(self.brand_lookup.keys())

    def normalize(self, raw: Any, threshold: float | None = None) -> dict[str, Any]:
        """Normalize a single brand string using the precomputed index."""
        thr = self.threshold if threshold is None else float(threshold)
        return normalize_one(raw, self.brand_list, self.brand_lookup, thr)

    def normalize_batch(
        self, raw_brands: list[Any], threshold: float | None = None
    ) -> list[dict[str, Any]]:
        """Normalize a sequence of raw brand strings."""
        return [self.normalize(b, threshold=threshold) for b in raw_brands]
