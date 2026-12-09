"""Evaluate the safety-aware normaliser against the plain fuzzy normaliser.

Three levels, all on Gemini's REAL readings of RxHandBD medicine crops:

1. Name level: for every reading, is it auto-resolved correctly, auto-resolved
   to a WRONG drug (silent, dangerous), or flagged for the pharmacist (visible)?
   Baseline = plain fuzzy matching at thresholds 0.70-0.97; safe = SafeNormalizer
   over a grid of settings. Pareto frontier: fewest wrong drugs for a given
   share of correct automatic matches.
2. Matched comparison: at the same wrong-drug rate, how many more correct
   automatic matches does the safe normaliser keep? Prescription-level bootstrap
   over readings gives a 95% interval.
3. Prescription level: prescriptions built from real readings (as in real_rx);
   reports interaction recall, false alerts, and the share of prescriptions that
   SILENTLY miss a major interaction (missed, and no drug on it was flagged).

    python -m src.safe_norm_eval
"""

from __future__ import annotations

import itertools
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from src.catalogue import clean_name  # noqa: E402
from src.ddi import load_ddi  # noqa: E402
from src.metrics import score_alerts  # noqa: E402
from src.normalize import CatalogueNormalizer, SafeNormalizer  # noqa: E402
from src.screen import screen_prescription  # noqa: E402

CAT = "data/processed/catalogue_bd.csv"
C = ["#257de0", "#f47230", "#00b894"]
INK, INK2 = "#1f1f1f", "#6b6b6b"


def outcomes(norm, reads, gold):
    out = []
    for g, r in reads:
        res = norm.normalize(r)
        if res["abstained"]:
            out.append("flag")
        elif set(res["matched_generic"]) == gold[g]:
            out.append("correct")
        else:
            out.append("wrong")
    return np.array(out)


def rates(o):
    return {k: float((o == k).mean()) for k in ("correct", "wrong", "flag")}


def pareto(df):
    """Rows not dominated (higher correct AND lower wrong)."""
    keep = []
    for i, r in df.iterrows():
        dom = ((df.correct >= r.correct) & (df.wrong <= r.wrong) &
               ((df.correct > r.correct) | (df.wrong < r.wrong))).any()
        if not dom:
            keep.append(i)
    return df.loc[keep].sort_values("wrong")


def interp_correct(base, wrong):
    b = base.sort_values("wrong")
    return float(np.interp(wrong, b.wrong.values, b.correct.values))


def rx_level(norm, keep, readings, gold_gen, lk, reps=10, n_rx=500, seed=42):
    rows = []
    for rep in range(reps):
        rng = np.random.default_rng([seed, rep])
        ref, pred = [], []
        silent_major = flagged_rx = 0
        for i in range(n_rx):
            rid = f"R{rep}_{i:03d}"
            k = int(np.clip(1 + rng.poisson(4.06), 1, 10))
            picks = rng.choice(len(keep), size=min(k, len(keep)), replace=False)
            g_all, p_all, any_flag = [], [], False
            for j in picks:
                b = keep[j]
                r = readings[b][rng.integers(len(readings[b]))]
                res = norm.normalize(r)
                g_all += gold_gen[b]
                p_all += res["matched_generic"] or []
                any_flag |= res["abstained"]
            R = screen_prescription(rid, g_all, lk, include_unknown_ddi=False)
            P = screen_prescription(rid, p_all, lk, include_unknown_ddi=False)
            ref += R
            pred += P
            pk = {(a["drug_a"], a["drug_b"]) for a in P if a["alert_type"] == "ddi"}
            missed_major = any(a["alert_type"] == "ddi" and a["severity"] == "major"
                               and (a["drug_a"], a["drug_b"]) not in pk for a in R)
            flagged_rx += any_flag
            silent_major += missed_major and not any_flag
        s = score_alerts(ref, pred, "ddi")
        fp_major = sum(1 for a in pred if a["alert_type"] == "ddi" and a["severity"] == "major") \
            - s["tp"]  # upper bound proxy not used
        rows.append({"swr": s["swr"], "recall": s["recall"], "precision": s["precision"],
                     "rx_flagged": flagged_rx / n_rx,
                     "rx_silent_major_miss": silent_major / n_rx})
    return pd.DataFrame(rows).agg(["mean", "std"])


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    d = pd.read_csv("results/recognition/gemini_rxhandbd.csv", keep_default_na=False)
    base85 = CatalogueNormalizer(CAT, 0.85)
    gold = {g: set(base85.normalize(g)["matched_generic"] or []) for g in d.gold.unique()}
    reads = list(zip(d.gold, d.vlm_text))

    # 1. name level
    base_rows = []
    for t in np.round(np.arange(0.70, 0.975, 0.01), 2):
        base_rows.append({"family": "baseline", "threshold": t,
                          **rates(outcomes(CatalogueNormalizer(CAT, t), reads, gold))})
    base = pd.DataFrame(base_rows)
    safe_rows = []
    for acc, m, sl, ca in itertools.product([0.86, 0.88, 0.90, 0.92, 0.94],
                                            [0.04, 0.06, 0.08, 0.10], [3, 4, 5],
                                            [False, True]):
        o = outcomes(SafeNormalizer(CAT, 0.85, acc, m, sl, ca), reads, gold)
        safe_rows.append({"family": "safe", "accept": acc, "margin": m,
                          "short_len": sl, "class_aware": ca, **rates(o)})
    safe = pd.DataFrame(safe_rows)
    os.makedirs("results/tables", exist_ok=True)
    pd.concat([base, safe]).to_csv("results/tables/safe_norm_grid.csv", index=False)
    front = pareto(safe)
    front["baseline_correct_at_same_wrong"] = front.wrong.map(lambda w: interp_correct(base, w))
    front["gain_correct"] = front.correct - front.baseline_correct_at_same_wrong
    front.to_csv("results/tables/safe_norm_frontier.csv", index=False)

    # 2. pick the frontier point with the largest gain among wrong <= 3.5%
    cand = front[front.wrong <= 0.035].sort_values("gain_correct", ascending=False)
    best = cand.iloc[0]
    best_norm = SafeNormalizer(CAT, 0.85, best.accept, best.margin, int(best.short_len),
                               bool(best.class_aware))
    o_safe = outcomes(best_norm, reads, gold)
    # baseline threshold giving the closest wrong rate
    bt = base.iloc[(base.wrong - best.wrong).abs().argsort().iloc[0]].threshold
    o_bt = outcomes(CatalogueNormalizer(CAT, bt), reads, gold)
    o_85 = outcomes(base85, reads, gold)
    rng = np.random.default_rng(42)
    diffs = []
    n = len(reads)
    for _ in range(2000):
        ix = rng.integers(n, size=n)
        diffs.append(((o_safe[ix] == "correct").mean() - (o_bt[ix] == "correct").mean(),
                      (o_safe[ix] == "wrong").mean() - (o_bt[ix] == "wrong").mean(),
                      (o_safe[ix] == "wrong").mean() - (o_85[ix] == "wrong").mean()))
    diffs = np.array(diffs)
    ci = lambda v: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]  # noqa: E731
    summary = {
        "n_readings": n,
        "baseline_0.85": rates(o_85),
        "baseline_matched_threshold": float(bt),
        "baseline_matched": rates(o_bt),
        "safe_setting": {"accept": float(best.accept), "margin": float(best.margin),
                         "short_len": int(best.short_len),
                         "class_aware": bool(best.class_aware)},
        "safe": rates(o_safe),
        "safe_minus_matched_correct": [float(diffs[:, 0].mean()), *ci(diffs[:, 0])],
        "safe_minus_matched_wrong": [float(diffs[:, 1].mean()), *ci(diffs[:, 1])],
        "safe_minus_0.85_wrong": [float(diffs[:, 2].mean()), *ci(diffs[:, 2])],
        "wrong_exact_other_brand_floor": float(np.mean([
            clean_name(r) in base85.lookup and set(base85.lookup[clean_name(r)]) != gold[g]
            for g, r in reads])),
    }
    flags = pd.Series([best_norm.normalize(r).get("flag") for _, r in reads]).value_counts()
    summary["safe_flag_reasons"] = {str(k): int(v) for k, v in flags.items()}

    # 3. prescription level
    lk = load_ddi(cfg["paths"]["ddinter"], include_unknown=False)
    d["brand"] = d.gold.map(clean_name)
    gold_gen = {b: base85.normalize(b)["matched_generic"] for b in d.brand.unique()}
    keep = [b for b, g in gold_gen.items() if g]
    readings = {b: d.loc[d.brand == b, "vlm_text"].tolist() for b in keep}
    rx = {}
    for name, norm in [("baseline_0.85", base85),
                       (f"baseline_{bt:.2f}", CatalogueNormalizer(CAT, bt)),
                       ("safe", best_norm)]:
        r = rx_level(norm, keep, readings, gold_gen, lk)
        rx[name] = {k: [round(float(r.loc["mean", k]), 4), round(float(r.loc["std", k]), 4)]
                    for k in r.columns}
    summary["prescription_level"] = rx
    with open("results/tables/safe_norm_summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))

    # figure
    os.makedirs("results/figures", exist_ok=True)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    b = base.sort_values("threshold")
    ax.plot(b.wrong * 100, b.correct * 100, color=C[0], marker="o", ms=3,
            label="Plain fuzzy matching (threshold 0.70-0.97)")
    for t in (0.75, 0.85, 0.95):
        r = b[np.isclose(b.threshold, t)].iloc[0]
        ax.annotate(f"{t:.2f}", (r.wrong * 100, r.correct * 100), xytext=(5, -10),
                    textcoords="offset points", fontsize=8, color=INK)
    ax.scatter(safe.wrong * 100, safe.correct * 100, s=9, color=C[1], alpha=.35,
               label="Safety-aware settings")
    f2 = front.sort_values("wrong")
    ax.plot(f2.wrong * 100, f2.correct * 100, color=C[1], lw=2,
            label="Safety-aware, best settings")
    ax.scatter([best.wrong * 100], [best.correct * 100], s=60, color=C[1],
               edgecolor="white", zorder=5)
    ax.axvline(summary["wrong_exact_other_brand_floor"] * 100, color=INK2, ls="--", lw=1)
    ax.text(summary["wrong_exact_other_brand_floor"] * 100 + 0.2, ax.get_ylim()[1] - 2.5,
            "Floor: read as another\nreal brand exactly", fontsize=8, color=INK, va="top")
    ax.set_xlabel("Readings resolved to the WRONG drug (%)")
    ax.set_ylabel("Readings resolved correctly, automatically (%)")
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.grid(color="#e6e6e6")
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    fig.savefig("results/figures/fig5_safe_normaliser.png", dpi=300, bbox_inches="tight")


if __name__ == "__main__":
    main()
