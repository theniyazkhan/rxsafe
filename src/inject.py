"""Controlled character-level error injection for medicine names (Stage R simulation).

Two corruption models:

* ``uniform``: every edit is a random substitution / deletion / insertion with
  letters drawn uniformly from a-z. This is the "random noise" baseline.
* ``visual`` (default): substitutions follow a handwriting confusion prior of
  visually similar letter groups (a/o/u, n/m/r/h, l/i/t/1, e/c, ...). Once real
  recogniser output exists, ``ConfusionModel.from_pairs()`` estimates the
  substitution table from (gold, recognised) pairs and replaces this prior.

Every call is driven by an explicit ``numpy.random.Generator`` so runs are
reproducible from the seed alone.

Realised CER is always measured afterwards with Levenshtein distance; the
target rate is only the per-character edit probability.
"""

from __future__ import annotations

import string
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
from rapidfuzz.distance import Levenshtein

ALPHABET = string.ascii_lowercase

# Visually confusable groups in cursive / hurried Latin handwriting.
VISUAL_GROUPS = [
    "aou", "ce", "nmruvw", "hkb", "ilt", "jy", "gq", "pq", "fl", "dcl", "sz",
    "xk", "ea",
]

# Share of each edit type. Handwriting recognisers mostly substitute.
DEFAULT_OP_WEIGHTS = {"sub": 0.65, "del": 0.20, "ins": 0.15}


def _visual_table() -> dict[str, dict[str, float]]:
    table: dict[str, Counter] = defaultdict(Counter)
    for grp in VISUAL_GROUPS:
        for a in grp:
            for b in grp:
                if a != b:
                    table[a][b] += 1.0
    out: dict[str, dict[str, float]] = {}
    for a in ALPHABET:
        row = table.get(a, Counter())
        # small floor so every letter can still become any letter
        for b in ALPHABET:
            if b != a:
                row[b] += 0.02
        tot = sum(row.values())
        out[a] = {b: v / tot for b, v in row.items()}
    return out


@dataclass
class ConfusionModel:
    """Substitution table plus edit-type mix."""

    sub_table: dict[str, dict[str, float]] = field(default_factory=dict)
    op_weights: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_OP_WEIGHTS)
    )
    name: str = "custom"

    @classmethod
    def uniform(cls) -> "ConfusionModel":
        table = {a: {b: 1 / 25 for b in ALPHABET if b != a} for a in ALPHABET}
        return cls(table, dict(DEFAULT_OP_WEIGHTS), "uniform")

    @classmethod
    def visual(cls) -> "ConfusionModel":
        return cls(_visual_table(), dict(DEFAULT_OP_WEIGHTS), "visual")

    @classmethod
    def from_pairs(cls, pairs: list[tuple[str, str]], smoothing: float = 0.05
                   ) -> "ConfusionModel":
        """Estimate substitutions and op mix from (gold, recognised) string pairs.

        Use this on Stage R output (e.g. Gemini/TrOCR readings of RxHandBD crops)
        so injected errors resemble the real recogniser's errors.
        """
        subs: dict[str, Counter] = defaultdict(Counter)
        ops = Counter()
        for gold, pred in pairs:
            g, p = gold.lower(), pred.lower()
            for op in Levenshtein.editops(g, p):
                tag = op.tag
                if tag == "replace":
                    ops["sub"] += 1
                    subs[g[op.src_pos]][p[op.dest_pos]] += 1
                elif tag == "delete":
                    ops["del"] += 1
                elif tag == "insert":
                    ops["ins"] += 1
        table: dict[str, dict[str, float]] = {}
        for a in ALPHABET:
            row = Counter({b: smoothing for b in ALPHABET if b != a})
            for b, v in subs.get(a, {}).items():
                if b != a and b in ALPHABET:
                    row[b] += v
            tot = sum(row.values())
            table[a] = {b: v / tot for b, v in row.items()}
        total_ops = sum(ops.values())
        weights = (
            {k: ops[k] / total_ops for k in ("sub", "del", "ins")}
            if total_ops else dict(DEFAULT_OP_WEIGHTS)
        )
        return cls(table, weights, "estimated")

    def substitute(self, ch: str, rng: np.random.Generator) -> str:
        row = self.sub_table.get(ch)
        if not row:
            return ALPHABET[rng.integers(26)]
        keys = list(row.keys())
        probs = np.fromiter(row.values(), dtype=float)
        return keys[rng.choice(len(keys), p=probs / probs.sum())]


def get_model(name: str) -> ConfusionModel:
    if name == "uniform":
        return ConfusionModel.uniform()
    if name == "visual":
        return ConfusionModel.visual()
    if name.endswith(".json"):  # measured model saved by `src.recognize score`
        import json
        with open(name, encoding="utf-8") as f:
            d = json.load(f)
        return ConfusionModel(d["sub_table"], d["op_weights"], "estimated")
    raise ValueError(f"unknown confusion model '{name}'")


def corrupt(text: str, cer: float, rng: np.random.Generator,
            model: ConfusionModel | None = None) -> str:
    """Apply character edits with per-character probability ``cer``.

    Spaces and digits are never edited, so ``cer`` acts on letters only.
    """
    if cer <= 0 or not text:
        return text
    model = model or ConfusionModel.visual()
    ops = list(model.op_weights.keys())
    w = np.array([model.op_weights[o] for o in ops], dtype=float)
    w = w / w.sum()
    out: list[str] = []
    for ch in text:
        low = ch.lower()
        if low not in ALPHABET or rng.random() >= cer:
            out.append(ch)
            continue
        op = ops[rng.choice(len(ops), p=w)]
        if op == "sub":
            out.append(model.substitute(low, rng))
        elif op == "del":
            continue
        else:  # insertion after the current char
            out.append(ch)
            out.append(model.substitute(low, rng))
    result = "".join(out)
    return result if result.strip() else text[:1]


def cer(reference: str, hypothesis: str) -> float:
    """Character error rate = Levenshtein distance / reference length."""
    if not reference:
        return 0.0 if not hypothesis else 1.0
    return Levenshtein.distance(reference.lower(), hypothesis.lower()) / len(reference)


def corpus_cer(pairs: list[tuple[str, str]]) -> float:
    """Micro-averaged CER over many (reference, hypothesis) pairs."""
    num = sum(Levenshtein.distance(r.lower(), h.lower()) for r, h in pairs)
    den = sum(len(r) for r, _ in pairs)
    return num / den if den else 0.0
