"""Map Bangladeshi catalogue generic strings to DDInter drug names.

Catalogue generics look like "Metformin Hydrochloride", "Esomeprazole Magnesium
Trihydrate", "Neomycin + Polymixin B Eye Prep" or "Paracetamol". DDInter uses
USAN-style parent compounds ("metformin", "esomeprazole", "acetaminophen").

`to_ddinter_components()` splits a catalogue generic into components and maps
each one to a DDInter name when it can. Components it cannot map are kept in
cleaned form and reported as unmapped; that unmapped share is itself a
normalisation-coverage statistic for the thesis.
"""

from __future__ import annotations

import re

from src.ddi import GENERIC_SYNONYMS

# Salt, ester, hydrate and formulation words that DDInter omits.
SALT_WORDS = {
    "hydrochloride", "hcl", "dihydrochloride", "sodium", "potassium", "maleate",
    "sulphate", "sulfate", "bromide", "acetate", "tartrate", "bitartrate",
    "citrate", "phosphate", "mesylate", "mesilate", "besylate", "besilate",
    "fumarate", "succinate", "monohydrate", "trihydrate", "dihydrate",
    "hemihydrate", "sesquihydrate", "magnesium", "calcium", "dipropionate",
    "propionate", "hyclate", "hydrobromide", "nitrate", "valerate",
    "acetonide", "furoate", "xinafoate", "disodium", "trometamol",
    "tromethamine", "embonate", "pamoate", "lactate", "gluconate",
    "medoxomil", "cilexetil", "axetil", "proxetil", "pivoxil", "anhydrous",
    "base", "usp", "bp", "ip", "dmso", "oxalate", "napadisilate",
    "hydrogen", "decanoate", "enanthate", "palmitate", "stearate",
}
FORM_WORDS = {
    "eye", "ear", "nasal", "topical", "prep", "prep.", "preparation",
    "preparations", "drops", "drop", "cream", "ointment", "gel", "e/e",
    "oral", "solution", "suspension", "inhaler", "spray", "injection",
    "lotion", "shampoo", "mouthwash", "vaginal", "rectal", "ophthalmic",
    "otic", "dermal", "film", "coated", "sr", "er", "xr", "mr", "cr",
}
# Extra BAN/INN -> USAN spellings observed in the Bangladeshi catalogue.
EXTRA_SYNONYMS = {
    "salbutamol": "salbutamol",
    "cephradine": "cefradine",
    "polymixin b": "polymyxin b",
    "polymixin": "polymyxin b",
    "frusemide": "furosemide",
    "lignocaine": "lidocaine",
    "adrenaline": "epinephrine",
    "noradrenaline": "norepinephrine",
    "glibenclamide": "glyburide",
    "chlorpheniramine": "chlorphenamine",
    "phytomenadione": "phytonadione",
    "rifampicin": "rifampin",
    "sulphamethoxazole": "sulfamethoxazole",
    "sulphasalazine": "sulfasalazine",
    "silver sulphadiazine": "silver sulfadiazine",
    "co-trimoxazole": "sulfamethoxazole + trimethoprim",
    "cotrimoxazole": "sulfamethoxazole + trimethoprim",
    "oestradiol": "estradiol",
    "thyroxine": "levothyroxine",
    "levothyroxine": "levothyroxine",
    "bendrofluazide": "bendroflumethiazide",
    "isosorbide mononitrate": "isosorbide mononitrate",
    "isosorbide dinitrate": "isosorbide dinitrate",
    "glyceryl trinitrate": "nitroglycerin",
    "ciclosporin": "cyclosporine",
    "colecalciferol": "cholecalciferol",
    "vitamin d": "cholecalciferol",
    "vitamin d3": "cholecalciferol",
    "vitamin k1": "phytonadione",
    "esomeprazole magnesium": "esomeprazole",
    "amoxycillin": "amoxicillin",
    "flucloxacillin": "flucloxacillin",
    "dicycloverine": "dicyclomine",
    "hyoscine butylbromide": "butylscopolamine",
    "hyoscine": "scopolamine",
    "pethidine": "meperidine",
    "paracetamol": "acetaminophen",
    "aspirin": "acetylsalicylic acid",
    "acetylsalicylic acid": "acetylsalicylic acid",
    "phenoxymethyl penicillin": "phenoxymethylpenicillin",
    "phenoxymethyl": "phenoxymethylpenicillin",
    "aluminium hydroxide": "aluminum hydroxide",
    "aluminium": "aluminum hydroxide",
    "enoxaprin": "enoxaparin",
    "ferrous sulphate": "ferrous sulfate anhydrous",
    "ferrous fumarate": "ferrous fumarate",
    "calcium carbonate": "calcium carbonate",
    "zinc sulphate": "zinc sulfate",
}

_SPLIT = re.compile(r"\s*\+\s*|\s*&\s*|\s+and\s+|\s*,\s*")
_PCT = re.compile(r"\b\d+(\.\d+)?\s*%")
_PAREN = re.compile(r"\(([^)]*)\)")


def _clean(s: str) -> str:
    s = s.lower()
    s = _PCT.sub(" ", s)
    s = s.replace("-", " - ").replace("/", " / ")
    s = " ".join(s.split())
    return s.replace(" - ", "-").replace(" / ", "/")


def _strip_words(tokens: list[str]) -> list[str]:
    keep = [t for t in tokens if t not in FORM_WORDS]
    # Strip salt words, but never strip a token that is the whole name
    # (e.g. "sodium chloride" must keep both words, "calcium" alone stays).
    stripped = [t for t in keep if t not in SALT_WORDS]
    return stripped if stripped else keep


def candidate_names(component: str) -> list[str]:
    """Ordered candidate DDInter spellings for one catalogue component."""
    comp = _clean(component)
    cands: list[str] = []
    paren = _PAREN.findall(comp)
    base = _PAREN.sub(" ", comp)
    base = " ".join(base.split())
    for text in [base, *[p.strip() for p in paren]]:
        if not text:
            continue
        cands.append(text)
        toks = text.split()
        st = " ".join(_strip_words(toks))
        cands.append(st)
        # progressively drop trailing tokens ("iron polymaltose complex" -> "iron")
        for k in range(len(toks) - 1, 0, -1):
            cands.append(" ".join(toks[:k]))
    out: list[str] = []
    for c in cands:
        for v in (c, EXTRA_SYNONYMS.get(c, c), GENERIC_SYNONYMS.get(c, c)):
            v = v.strip()
            if v and v not in out:
                out.append(v)
    return out


def map_component(component: str, ddinter_names: set[str]) -> tuple[str, bool]:
    """Return (name, mapped). `name` is the DDInter name if mapped, else cleaned."""
    cands = candidate_names(component)
    for c in cands:
        if c in ddinter_names:
            return c, True
        # synonym may expand to a combination (co-trimoxazole)
        if "+" in c:
            parts = [p.strip() for p in c.split("+")]
            if all(p in ddinter_names for p in parts):
                return c, True
    fallback = cands[1] if len(cands) > 1 else (cands[0] if cands else "")
    return fallback, False


def split_components(generic: str) -> list[str]:
    if not isinstance(generic, str) or not generic.strip():
        return []
    return [p for p in (x.strip() for x in _SPLIT.split(generic)) if p]


def to_ddinter_components(
    generic: str, ddinter_names: set[str]
) -> tuple[list[str], list[str]]:
    """Split and map a catalogue generic. Returns (all_names, unmapped_names)."""
    names: list[str] = []
    unmapped: list[str] = []
    for comp in split_components(generic):
        name, ok = map_component(comp, ddinter_names)
        for n in (p.strip() for p in name.split("+")):
            if n and n not in names:
                names.append(n)
                if not ok:
                    unmapped.append(n)
    return names, unmapped
