"""Stage N v2: a stronger, safety-aware normaliser for real prescription text.

The first normaliser (``CatalogueNormalizer`` / ``SafeNormalizer``) matches the
whole reading against catalogue BRAND names only. Real prescription lines break
that in four ways, all seen on the 200-page set:

1. extra words around the brand: strength ("500 mg"), dosage form ("Tab",
   "suppository", "nasal drop"), release codes ("SR", "MUPS") and the reader's
   "?" marks;
2. names written as GENERICS (ceftriaxone, omeprazole), mostly in inpatient
   orders, which a brand index cannot match;
3. common hospital abbreviations (KCl, GTN) and British/US name pairs
   (pethidine/meperidine, paracetamol/acetaminophen);
4. near-misses whose closest brand is a different drug (handled by the
   safety rules inherited from ``SafeNormalizer``).

``NormaliserV2`` tries, in order: exact brand, exact generic or abbreviation,
the same two on the cleaned text, the safety-aware fuzzy brand match on the
cleaned text, and finally a strict fuzzy generic match. Exact matches are
always trusted; every fuzzy match keeps the flag-for-pharmacist rules.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd
from rapidfuzz import fuzz, process

from src.catalogue import clean_name
from src.normalize import SafeNormalizer

FORM = re.compile(
    r"\b(tab|tabs|tablet|cap|caps|capsule|syp|syrup|susp|suspension|inj|injection|iv|im|"
    r"drop|drops|nasal|eye|ear|oral|cream|oint|ointment|gel|lotion|shampoo|spray|solution|sol|"
    r"suppository|suppo|supp|powder|sachet|inhaler|nebuliser|nebulizer|respules|"
    r"sr|er|xr|cr|mr|mups|rtd|forte)\b", re.I)
STRENGTH = re.compile(r"\b\d+(\.\d+)?\s*(mg|mcg|g|gm|ml|iu|%|unit|units)?\b", re.I)
SALT = {"hydrochloride", "hcl", "tromethamine", "maleate", "mesylate", "besylate", "citrate",
        "sulphate", "sulfate", "sodium", "potassium", "calcium", "magnesium", "succinate",
        "tartrate", "fumarate", "bromide", "acetate", "phosphate", "monohydrate", "dihydrate"}
# Standard abbreviations and name pairs (British/INN -> DDInter name).
SYNONYM = {"kcl": "potassium chloride",
           "gtn": "nitroglycerin", "glyceryl trinitrate": "nitroglycerin",
           "pethidine": "meperidine", "paracetamol": "acetaminophen",
           "salbutamol": "albuterol", "frusemide": "furosemide",
           "adrenaline": "epinephrine", "noradrenaline": "norepinephrine",
           "lignocaine": "lidocaine", "glibenclamide": "glyburide"}


def clean_reading(raw: Any) -> str:
    """Drop the reader's '?', alternatives after ' / ', strengths and form words."""
    if not isinstance(raw, str):
        return ""
    s = raw.replace("?", " ").split(" / ")[0]
    s = STRENGTH.sub(" ", s)
    s = FORM.sub(" ", s)
    return clean_name(s)


class NormaliserV2(SafeNormalizer):
    def __init__(self, catalogue_csv: str, ddinter_names: set[str], threshold: float = 0.85,
                 accept: float = 0.86, margin: float = 0.04, short_len: int = 5,
                 class_aware: bool = True, generic_fuzzy: float = 0.92) -> None:
        super().__init__(catalogue_csv, threshold, accept, margin, short_len, class_aware)
        cat = pd.read_csv(catalogue_csv, keep_default_na=False)
        gen: dict[str, str] = {}
        for raw, ddi in zip(cat.generic_raw, cat.ddi_generics):
            if ddi and " + " not in ddi:
                gen.setdefault(self._strip_salt(clean_name(raw)), ddi)
        for n in ddinter_names:
            gen.setdefault(clean_name(n), n)
        for k, v in SYNONYM.items():
            gen[k] = v
        self.generics = gen
        self.generic_list = sorted(gen)
        self.generic_fuzzy = generic_fuzzy

    @staticmethod
    def _strip_salt(s: str) -> str:
        t = s.split()
        while len(t) > 1 and t[-1] in SALT and t[-2] not in SALT:
            t = t[:-1]
        return " ".join(t)

    def _exact(self, q: str, brand_ok: bool = True) -> dict[str, Any] | None:
        if not q:
            return None
        if q in SYNONYM:
            return {"matched_brand": None, "matched_generic": [SYNONYM[q]], "route": "generic"}
        if brand_ok and q in self.lookup:
            return {"matched_brand": q, "matched_generic": self.lookup[q], "route": "brand"}
        g = self.generics.get(q) or self.generics.get(self._strip_salt(q))
        if g:
            return {"matched_brand": None, "matched_generic": [g], "route": "generic"}
        return None

    def normalize(self, raw: Any) -> dict[str, Any]:
        key = "v2|" + str(raw)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        full, cleaned = clean_name(str(raw).replace("?", " ")) if isinstance(raw, str) else "", clean_reading(raw)
        res = None
        # whole text, cleaned text, then parts written as alternatives ("KT/KCL")
        parts = [clean_reading(x) for x in str(raw).split("/")] if isinstance(raw, str) and "/" in raw else []
        # parts that name DIFFERENT drugs ("KT/KCL": ketorolac or potassium chloride) are
        # ambiguous: flag the line for the pharmacist instead of picking one
        hits = [e for e in (self._exact(q) for q in parts) if e]
        if len({tuple(sorted(e["matched_generic"])) for e in hits}) > 1:
            res = {"query_clean": cleaned, "matched_brand": None, "matched_generic": None,
                   "score": 0.0, "abstained": True, "flag": "slash_conflict", "route": None}
            self._cache[key] = res
            return res
        for q in dict.fromkeys([full, cleaned, *parts]):
            e = self._exact(q)
            if e:
                res = {"query_clean": q, "score": 1.0, "abstained": False, "flag": None, **e}
                break
        # first word of a multi-word line: an exact BRAND only, and only if it is not short
        first = cleaned.split(" ")[0] if cleaned else ""
        if res is None and " " in cleaned and len(first) > 3:
            e = self._exact(first)
            if e and e["route"] == "brand":
                res = {"query_clean": first, "score": 1.0, "abstained": False, "flag": None, **e}
        if res is None and cleaned:
            s = SafeNormalizer.normalize(self, cleaned)
            if not s["abstained"]:
                res = {**s, "route": "brand_fuzzy"}
            else:
                g = process.extractOne(cleaned, self.generic_list, scorer=fuzz.ratio,
                                       score_cutoff=self.generic_fuzzy * 100)
                if g and len(cleaned.replace(" ", "")) > self.short_len:
                    res = {"query_clean": cleaned, "matched_brand": None,
                           "matched_generic": [self.generics[g[0]]], "score": g[1] / 100,
                           "abstained": False, "flag": None, "route": "generic_fuzzy"}
                else:
                    res = {**s, "route": None}
        if res is None:
            res = {"query_clean": cleaned, "matched_brand": None, "matched_generic": None,
                   "score": 0.0, "abstained": True, "flag": "empty", "route": None}
        self._cache[key] = res
        return res
