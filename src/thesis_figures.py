"""Two result charts added to the thesis in v10.5/v10.6.

    python -m src.thesis_figures

  * fig6_gemini_confusion.png       Gemini's letter confusion matrix (Figure 4.6)
  * fig7_reference_sensitivity.png  real-page scores under the two references (Figure 4.8)

Both are drawn from results files in this repository, in the style of
src/figures.py, at 300 dpi. Summary values go to
results/tables/thesis_figures_v105.json.
"""

from __future__ import annotations

import json
import os
from collections import Counter

import numpy as np
import pandas as pd
from rapidfuzz.distance import Levenshtein

from src.catalogue import clean_name
from src.figures import C, FIG, INK, plt  # also sets the shared style

TAB = "results/tables"
REC = "results/recognition"
plt.rcParams["axes.axisbelow"] = True
plt.rcParams["font.size"] = 12  # these charts are printed about 6 inches wide
BLUES = plt.matplotlib.colors.LinearSegmentedColormap.from_list(
    "seq", ["#f4f8fd", "#a9c9f2", "#257de0", "#0b3f7a"])


def _save(fig, name: str) -> None:
    fig.savefig(f"{FIG}/{name}")
    plt.close(fig)
    print("wrote", f"{FIG}/{name}")


def _title(ax, letter: str, text: str) -> None:
    ax.set_title(f"({letter}) {text}", loc="left", fontsize=12, color=INK, pad=8)


# --------------------------------------------------------------------------
# Gemini's letter confusion matrix
# --------------------------------------------------------------------------
def gemini_pairs() -> list[tuple[str, str]]:
    df = pd.read_csv(f"{REC}/gemini_rxhandbd.csv", keep_default_na=False)
    pairs = [(clean_name(g), clean_name(p)) for g, p in zip(df.gold, df.vlm_text)]
    return [(g, p) for g, p in pairs if g]


def fig_gemini_confusion() -> dict:
    """Count letter substitutions the same way the measured error model does."""
    subs, ops = Counter(), Counter()
    for g, p in gemini_pairs():
        for op in Levenshtein.editops(g, p):
            if op.tag == "replace":
                ops["sub"] += 1
                a, b = g[op.src_pos], p[op.dest_pos]
                if a.isalpha() and b.isalpha():
                    subs[a, b] += 1
            elif op.tag == "delete":
                ops["del"] += 1
            else:
                ops["ins"] += 1
    letters = Counter()
    for (a, b), v in subs.items():
        letters[a] += v
        letters[b] += v
    keep = sorted(k for k, _ in letters.most_common(14))
    m = np.array([[subs[a, b] for b in keep] for a in keep])

    fig, ax = plt.subplots(figsize=(7.2, 6.0))
    im = ax.imshow(m, cmap=BLUES, vmin=0)
    for i in range(len(keep)):
        for j in range(len(keep)):
            if m[i, j]:
                ax.text(j, i, str(m[i, j]), ha="center", va="center", fontsize=10,
                        color="white" if m[i, j] > 0.55 * m.max() else INK)
    ax.set_xticks(range(len(keep)), keep)
    ax.set_yticks(range(len(keep)), keep)
    ax.set_xlabel("Letter Gemini wrote")
    ax.set_ylabel("True letter")
    ax.grid(False)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cb.set_label("Substitutions (count)")
    cb.outline.set_visible(False)
    fig.tight_layout()
    _save(fig, "fig6_gemini_confusion.png")
    top = sorted(subs.items(), key=lambda kv: -kv[1])[:8]
    return {"edits": dict(ops), "letter_subs": sum(subs.values()), "shown": int(m.sum()),
            "letters": keep, "top_pairs": [(f"{a}->{b}", v) for (a, b), v in top]}


# --------------------------------------------------------------------------
# Real-page scores under the two references
# --------------------------------------------------------------------------
METRICS = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1"),
           ("swr", "SWR"), ("major_recall", "Major recall")]


def _with_f1(r: dict) -> dict:
    p, q = r["precision"], r["recall"]
    return {**r, "f1": 2 * p * q / (p + q)}


def fig_reference_sensitivity() -> dict:
    p = json.load(open(f"{TAB}/thesis_stats.json"))["pages"]
    fig, axes = plt.subplots(2, 1, figsize=(10, 7.2), sharex=True)
    x = np.arange(len(METRICS))
    out = {}
    for ax, (k, letter, title) in zip(axes, [
            ("reference_g_v2", "a", "Reference mapped with v2 (main; 44 alerts, 11 Major)"),
            ("reference_g_v1", "b", "Reference mapped with plain (44 alerts, 14 Major)")]):
        for s, (key, lab, colour) in enumerate([
                ("gemini_plain", "Gemini + plain normaliser", C[0]),
                ("gemini_v2", "Gemini + improved normaliser (v2)", C[2])]):
            r = _with_f1(p[k][key])
            out[f"{k}/{key}"] = {m: round(r[m], 3) for m, _ in METRICS}
            v = [r[m] for m, _ in METRICS]
            bars = ax.bar(x - 0.2 + 0.4 * s, v, 0.37, color=colour, label=lab)
            for b in bars:
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.01,
                        f"{b.get_height():.2f}", ha="center", va="bottom", fontsize=10,
                        color=INK)
        ax.set_xticks(x, [m[1] for m in METRICS])
        ax.tick_params(axis="x", labelbottom=True)
        ax.grid(False, axis="x")
        ax.set_ylim(0, 1.12)
        ax.set_yticks(np.arange(0, 1.01, 0.2))
        ax.set_ylabel("Score")
        _title(ax, letter, title)
    axes[1].legend(loc="upper center", fontsize=10, ncol=2, bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout(h_pad=2)
    _save(fig, "fig7_reference_sensitivity.png")
    return out


def main() -> None:
    os.makedirs(FIG, exist_ok=True)
    info = {"gemini_confusion": fig_gemini_confusion(),
            "reference_sensitivity": fig_reference_sensitivity()}
    with open(f"{TAB}/thesis_figures_v105.json", "w") as f:
        json.dump(info, f, indent=1, default=float)
    print(json.dumps(info, indent=1, default=float))


if __name__ == "__main__":
    main()
