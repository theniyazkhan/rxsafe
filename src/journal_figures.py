"""Supporting figure for the journal version: baseline name matchers.

    python -m src.journal_figures   (after python -m src.journal_analyses)

Writes results/figures/s3fig_baseline_matchers.png.
"""

from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams["axes.axisbelow"] = True
plt.rcParams["font.size"] = 12
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
COL = {"indel": "#257de0", "levenshtein": "#00a37a", "jaro_winkler": "#8e5bd6", "phonetic": "#8a8a8a"}
NAME = {"indel": "Indel (plain normaliser)", "levenshtein": "Levenshtein",
        "jaro_winkler": "Jaro-Winkler", "phonetic": "Phonetic (Metaphone)"}


def main() -> None:
    c = pd.read_csv("results/tables/journal_baselines_curve.csv")
    b = json.load(open("results/tables/journal_baselines.json"))
    fig, ax = plt.subplots(figsize=(8.5, 5.6), dpi=300)
    for m in ("phonetic", "jaro_winkler", "indel", "levenshtein"):
        g = c[c.matcher == m].sort_values("threshold")
        ax.plot(g.wrong * 100, g.correct * 100, color=COL[m], lw=2, marker="o", ms=3.5,
                label=NAME[m], zorder=3)
    s = b["safety_aware"]["all_600"]
    ax.scatter(s["wrong"] * 100, s["correct"] * 100, s=110, color="#f47230", edgecolor="white",
               linewidth=1.5, zorder=5, label="Safety-aware rules, Indel")
    sl = b["safety_aware_levenshtein"]["all_600"]
    ax.scatter(sl["wrong"] * 100, sl["correct"] * 100, s=110, marker="D", color="#c0392b",
               edgecolor="white", linewidth=1.5, zorder=5, label="Safety-aware rules, Levenshtein")
    ax.axvline(1.0, color=INK2, ls="--", lw=1)
    ax.text(1.25, 80.6, "Floor: readings that spell\nanother real brand exactly", color=INK2, fontsize=9, va="top")
    ax.set_xlabel("Readings resolved to a WRONG drug (%)", color=INK)
    ax.set_ylabel("Readings resolved correctly, automatically (%)", color=INK)
    ax.set_xlim(0, 28)
    ax.set_ylim(60, 83)
    ax.grid(axis="both", color=GRID, lw=0.8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    h, lab = ax.get_legend_handles_labels()
    order = [lab.index(NAME[m]) for m in ("levenshtein", "jaro_winkler", "indel", "phonetic")] + [4, 5]
    ax.legend([h[i] for i in order], [lab[i] for i in order], frameon=False, fontsize=10, loc="lower right")
    fig.tight_layout()
    fig.savefig("results/figures/s3fig_baseline_matchers.png")
    print("saved")


if __name__ == "__main__":
    main()
