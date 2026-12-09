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


class CatalogueNormalizer:
    """Stage N over the full Bangladeshi catalogue (data/processed/catalogue_bd.csv).

    Maps a raw (possibly misrecognised) brand string to a sorted list of DDInter
    generic names. Exact cleaned matches are O(1); otherwise RapidFuzz
    ``fuzz.ratio`` picks the closest brand and abstains below ``threshold``.
    Brands listed with several different generics in the catalogue resolve to
    the union of their components (a real source of false alerts).
    Results are cached because sweeps re-query the same strings many times.
    """

    def __init__(self, catalogue_csv: str, threshold: float = 0.85,
                 extra: dict[str, list[str]] | None = None) -> None:
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"threshold must be between 0.0 and 1.0, got {threshold}")
        self.threshold = float(threshold)
        cat = pd.read_csv(catalogue_csv, keep_default_na=False)
        lookup: dict[str, set[str]] = {}
        for b, g in zip(cat["brand_clean"], cat["ddi_generics"]):
            if not b or not g:
                continue
            lookup.setdefault(b, set()).update(
                p.strip() for p in g.split(" + ") if p.strip())
        for b, gens in (extra or {}).items():
            lookup.setdefault(clean_name(b), set()).update(gens)
        self.lookup = {k: sorted(v) for k, v in sorted(lookup.items())}
        self.brand_list = list(self.lookup.keys())
        self._cache: dict[str, dict[str, Any]] = {}

    def normalize(self, raw: Any) -> dict[str, Any]:
        q = clean_name(raw)
        hit = self._cache.get(q)
        if hit is not None:
            return hit
        if q in self.lookup:
            res = {"query_clean": q, "matched_brand": q,
                   "matched_generic": self.lookup[q], "score": 1.0,
                   "abstained": False}
        elif not q:
            res = {"query_clean": q, "matched_brand": None,
                   "matched_generic": None, "score": 0.0, "abstained": True}
        else:
            best = process.extractOne(q, self.brand_list, scorer=fuzz.ratio,
                                      score_cutoff=self.threshold * 100)
            if best is None:
                res = {"query_clean": q, "matched_brand": None,
                       "matched_generic": None, "score": 0.0, "abstained": True}
            else:
                name, sc, _ = best
                res = {"query_clean": q, "matched_brand": name,
                       "matched_generic": self.lookup[name],
                       "score": float(sc) / 100.0, "abstained": False}
        self._cache[q] = res
        return res


class ExactNormalizer:
    """Oracle-style Stage N: exact cleaned lookup, no fuzzy repair ("gold N")."""

    def __init__(self, lookup: dict[str, list[str]]) -> None:
        self.lookup = {clean_name(k): sorted(v) for k, v in lookup.items()}

    def normalize(self, raw: Any) -> dict[str, Any]:
        q = clean_name(raw)
        gens = self.lookup.get(q)
        return {"query_clean": q, "matched_brand": q if gens else None,
                "matched_generic": gens, "score": 1.0 if gens else 0.0,
                "abstained": gens is None}


class SafeNormalizer(CatalogueNormalizer):
    """Safety-aware Stage N: auto-match only when the match is unambiguous.

    Instead of always taking the closest brand above ``threshold``, a fuzzy match
    is *flagged for the pharmacist* (returned as abstained, with a reason) when:

      * ``low_score``: similarity below ``accept`` (a stricter bar than the
        normal 0.85), unless no other drug is anywhere near;
      * ``rival``: another catalogue brand that resolves to a *different* drug
        (or, with ``class_aware``, a different therapeutic system) scores within
        ``margin`` of the best match, so the reading is ambiguous;
      * ``short``: the query has at most ``short_len`` letters and is not an
        exact match, since short names have the most look-alikes.

    Exact matches are always accepted. The goal is to turn silent wrong-drug
    substitutions into visible "please check" flags.
    """

    def __init__(self, catalogue_csv: str, threshold: float = 0.85,
                 accept: float = 0.90, margin: float = 0.06, short_len: int = 4,
                 class_aware: bool = False) -> None:
        super().__init__(catalogue_csv, threshold)
        self.accept, self.margin, self.short_len = accept, margin, short_len
        self.class_aware = class_aware
        cat = pd.read_csv(catalogue_csv, keep_default_na=False)
        self.cls = cat.groupby("brand_clean")["system_class"].first().to_dict()

    def _differs(self, a: str, b: str) -> bool:
        if self.class_aware:
            return self.cls.get(a, "") != self.cls.get(b, "")
        return set(self.lookup[a]) != set(self.lookup[b])

    def normalize(self, raw: Any) -> dict[str, Any]:
        q = clean_name(raw)
        key = "safe|" + q
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        if q in self.lookup or not q:
            res = dict(super().normalize(raw), flag=None)
            self._cache[key] = res
            return res
        cands = process.extract(q, self.brand_list, scorer=fuzz.ratio,
                                score_cutoff=(self.threshold - self.margin) * 100,
                                limit=15)
        res = {"query_clean": q, "matched_brand": None, "matched_generic": None,
               "score": 0.0, "abstained": True, "flag": "no_match"}
        if cands and cands[0][1] >= self.threshold * 100:
            best, sc, _ = cands[0]
            rivals = [c for c in cands[1:]
                      if c[1] >= sc - self.margin * 100 and self._differs(best, c[0])]
            if len(q.replace(" ", "")) <= self.short_len:
                res["flag"] = "short"
            elif rivals:
                res["flag"] = "rival"
            elif sc < self.accept * 100 and len(cands) > 1:
                res["flag"] = "low_score"
            else:
                res = {"query_clean": q, "matched_brand": best,
                       "matched_generic": self.lookup[best], "score": sc / 100.0,
                       "abstained": False, "flag": None}
            res["score"] = sc / 100.0
        self._cache[key] = res
        return res
