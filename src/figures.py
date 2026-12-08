"""Build thesis tables and figures from the latest experiment runs.

    python -m src.figures            # uses the newest run folder of each kind

Writes results/tables/*.csv and results/figures/*.png (300 dpi). Every figure
has a matching table so no number exists only as pixels.
"""

from __future__ import annotations

import glob
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# Validated categorical order (blue, orange, aqua). Contrast < 3:1 for 2 and 3,
# so every series is also direct-labelled / marker-coded and tabled.
C = ["#257de0", "#f47230", "#00b894"]
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
MARK = ["o", "s", "^"]
FIG, TAB = "results/figures", "results/tables"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "lines.linewidth": 2, "lines.markersize": 5,
    "legend.frameon": False, "savefig.dpi": 300, "savefig.bbox": "tight",
})


def latest(kind: str, pool: str) -> pd.DataFrame | None:
    runs = sorted(glob.glob(f"results/runs/*_{kind}_{pool}/{kind}.csv"))
    return pd.read_csv(runs[-1]) if runs else None


def ci(x: pd.Series) -> tuple[float, float, float]:
    m = x.mean()
    h = 1.96 * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else 0.0
    return m, m - h, m + h


def agg(df: pd.DataFrame, by: list[str], metrics: list[str]) -> pd.DataFrame:
    rows = []
    for k, g in df.groupby(by):
        k = k if isinstance(k, tuple) else (k,)
        row = dict(zip(by, k))
        row["realised_name_cer"] = g["realised_name_cer"].mean()
        for m in metrics:
            row[m], row[m + "_lo"], row[m + "_hi"] = ci(g[m])
        rows.append(row)
    return pd.DataFrame(rows)


def fig_propagation() -> None:
    mets = ["ddi_swr", "ddi_recall", "ddi_precision", "ddi_major_recall",
            "amr_presence_recall", "poly_recall", "name_correct", "name_abstain",
            "name_substituted"]
    frames = [d for d in (latest("propagation", p) for p in "AB") if d is not None]
    if not frames:
        return
    df = pd.concat(frames)
    t = agg(df, ["pool", "model", "target_cer"], mets)
    t.to_csv(f"{TAB}/propagation_summary.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    titles = {"A": "Pool A: common BD brands (live catalogue)",
              "B": "Pool B: catalogue brands (recognition isolated)"}
    for ax, pool in zip(axes, "AB"):
        sub = t[(t.pool == pool) & (t.model == "visual")]
        if sub.empty:
            continue
        for i, (m, lab) in enumerate([("ddi_swr", "Severity-weighted recall"),
                                      ("ddi_recall", "DDI recall"),
                                      ("ddi_precision", "DDI precision")]):
            x = sub["realised_name_cer"] * 100
            ax.fill_between(x, sub[m + "_lo"], sub[m + "_hi"], color=C[i], alpha=.15, lw=0)
            ax.plot(x, sub[m], color=C[i], marker=MARK[i], label=lab)
        gem = t[(t.pool == pool) & (t.model.astype(str).str.endswith(".json"))]
        if not gem.empty:
            ax.plot(gem["realised_name_cer"] * 100, gem["ddi_swr"], color=INK2,
                    ls=":", lw=1.6, label="SWR, Gemini-measured error pattern")
        op = "results/recognition/confusion_gemini.json"
        if os.path.exists(op):
            import json
            g_cer = json.load(open(op))["corpus_cer"] * 100
            ax.axvline(g_cer, color=INK2, lw=1, ls="--")
            ax.text(g_cer + 0.3, 0.84, f"Gemini measured\nCER {g_cer:.1f}%", fontsize=8,
                    color=INK, va="top")
        uni = t[(t.pool == pool) & (t.model == "uniform")]
        if not uni.empty:
            ax.plot(uni["realised_name_cer"] * 100, uni["ddi_swr"], color=C[0],
                    ls="--", lw=1.2, label="SWR, uniform-noise injection")
        ax.set_title(titles[pool], fontsize=10, color=INK, loc="left")
        ax.set_xlabel("Character error rate in medicine names (%)")
        ax.set_ylim(0, 1.02)
    axes[0].set_ylabel("Score vs. clean-name reference alerts")
    axes[0].legend(loc="lower left", fontsize=8)
    fig.savefig(f"{FIG}/fig1_propagation_curve.png")
    plt.close(fig)

    # name-level outcome composition
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, pool in zip(axes, "AB"):
        sub = t[(t.pool == pool) & (t.model == "visual")]
        if sub.empty:
            continue
        x = sub["realised_name_cer"] * 100
        ys = [sub["name_correct"], sub["name_abstain"], sub["name_substituted"]]
        labs = ["Resolved correctly", "Abstained (drug dropped)",
                "Resolved to a different drug"]
        ax.stackplot(x, *ys, colors=C, alpha=.9, edgecolor="white", linewidth=1,
                     labels=labs)
        ax.set_title(f"Pool {pool}", loc="left", fontsize=10, color=INK)
        ax.set_xlabel("Character error rate in medicine names (%)")
        ax.set_ylim(0, 1)
    axes[0].set_ylabel("Share of medicine names")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h[::-1], l[::-1], loc="upper center", ncol=3, fontsize=8,
               bbox_to_anchor=(0.5, 1.06))
    fig.savefig(f"{FIG}/fig2_name_outcomes.png")
    plt.close(fig)


def fig_decomposition() -> None:
    frames = [d for d in (latest("decomposition", p) for p in "AB") if d is not None]
    if not frames:
        return
    df = pd.concat(frames)
    df["failure"] = 1 - df["ddi_swr"]
    t = df.groupby(["pool", "target_cer", "R", "N"])["failure"].agg(["mean", "std"]).reset_index()
    rows = []
    for (pool, c), g in t.groupby(["pool", "target_cer"]):
        f = {(r.R, r.N): r["mean"] for _, r in g.iterrows()}
        r_only, n_only, both = f[("live", "gold")], f[("gold", "live")], f[("live", "live")]
        rows.append({"pool": pool, "target_cer": c, "fail_R_only": r_only,
                     "fail_N_only": n_only, "fail_both": both,
                     "interaction": both - r_only - n_only,
                     "share_N_of_sum": n_only / (r_only + n_only) if r_only + n_only else np.nan})
    d = pd.DataFrame(rows)
    d.to_csv(f"{TAB}/decomposition.csv", index=False)
    t.to_csv(f"{TAB}/decomposition_long.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, pool in zip(axes, "AB"):
        sub = d[d.pool == pool]
        if sub.empty:
            continue
        x = np.arange(len(sub))
        w = 0.26
        for i, (col, lab) in enumerate([("fail_R_only", "Recognition only"),
                                        ("fail_N_only", "Normalisation only"),
                                        ("fail_both", "Both (end to end)")]):
            bars = ax.bar(x + (i - 1) * w, sub[col], w - 0.03, color=C[i], label=lab)
            ax.bar_label(bars, fmt="%.2f", fontsize=7, padding=2, color=INK)
        ax.set_xticks(x, [f"CER {c:.0%}" for c in sub.target_cer])
        ax.set_title(f"Pool {pool}", loc="left", fontsize=10, color=INK)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Safety-screen failure (1 − SWR)")
    axes[0].legend(fontsize=8, loc="upper left")
    fig.savefig(f"{FIG}/fig3_decomposition.png")
    plt.close(fig)


def fig_control() -> None:
    frames = [d for d in (latest("control", p) for p in "AB") if d is not None]
    if not frames:
        return
    df = pd.concat(frames)
    t = df.groupby(["pool", "corrupted", "target_cer"]).agg(
        line_char_acc=("line_char_acc", "mean"), ddi_swr=("ddi_swr", "mean"),
        ddi_swr_sd=("ddi_swr", "std")).reset_index()
    t.to_csv(f"{TAB}/control.csv", index=False)
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, pool in zip(axes, "AB"):
        for i, (tgt, lab) in enumerate([("medicine", "Errors in medicine names only"),
                                        ("other", "Errors in dose/form/duration only")]):
            sub = t[(t.pool == pool) & (t.corrupted == tgt)].sort_values("line_char_acc")
            if sub.empty:
                continue
            ax.plot(sub.line_char_acc * 100, sub.ddi_swr, color=C[i], marker=MARK[i], label=lab)
        ax.invert_xaxis()
        ax.set_xlabel("Aggregate character accuracy of the prescription line (%)")
        ax.set_title(f"Pool {pool}", loc="left", fontsize=10, color=INK)
        ax.set_ylim(0, 1.02)
    axes[0].set_ylabel("Severity-weighted DDI recall")
    axes[0].legend(fontsize=8, loc="lower left")
    fig.savefig(f"{FIG}/fig4_control_token_accuracy.png")
    plt.close(fig)


def drug_level() -> None:
    """Failure by name length, neighbourhood density, class; logistic model."""
    import statsmodels.formula.api as smf

    for pool in "AB":
        runs = sorted(glob.glob(f"results/runs/*_drugs_{pool}"))
        if not runs:
            continue
        log = pd.read_csv(f"{runs[-1]}/drugs.csv", keep_default_na=False)
        nb = pd.read_csv(f"{runs[-1]}/neighbourhood.csv")
        cat = pd.read_csv("data/processed/catalogue_bd.csv", keep_default_na=False)
        from src.catalogue import clean_name
        cls = cat.groupby("brand_clean")["system_class"].first()
        d = log.merge(nb, on="gold_brand", how="left")
        d["fail"] = (d["outcome"] != "correct").astype(int)
        d["substituted"] = (d["outcome"] == "substituted").astype(int)
        d["system_class"] = d["gold_brand"].map(lambda b: cls.get(clean_name(b), "")).replace("", "Not in catalogue")
        d["len_bin"] = pd.cut(d["name_len"], [0, 4, 6, 8, 40], labels=["<=4", "5-6", "7-8", "9+"])
        d["nb_bin"] = pd.cut(d["neighbours_d2"], [-1, 0, 5, 20, 10_000], labels=["0", "1-5", "6-20", "21+"])
        out = []
        for col in ("system_class", "len_bin", "nb_bin"):
            g = d.groupby(["target_cer", col], observed=True).agg(
                n=("fail", "size"), fail_rate=("fail", "mean"),
                substitution_rate=("substituted", "mean")).reset_index()
            g.insert(1, "factor", col)
            g = g.rename(columns={col: "level"})
            out.append(g)
        pd.concat(out).to_csv(f"{TAB}/drug_failure_by_factor_{pool}.csv", index=False)
        try:
            d["log_neighbours"] = np.log1p(d["neighbours_d2"])
            d["in_cat"] = d["in_catalogue"].astype(int)
            terms = "name_len + log_neighbours + target_cer"
            if d["in_cat"].nunique() > 1:
                terms += " + in_cat"
            m = smf.logit(f"fail ~ {terms}", data=d).fit(disp=0)
            m.summary2().tables[1].to_csv(f"{TAB}/drug_failure_logit_{pool}.csv")
        except Exception as e:  # singular design etc.
            print(f"logit pool {pool} skipped: {e}")


def main() -> None:
    os.makedirs(FIG, exist_ok=True)
    os.makedirs(TAB, exist_ok=True)
    fig_propagation()
    fig_decomposition()
    fig_control()
    drug_level()
    print("tables:", sorted(os.listdir(TAB)))
    print("figures:", sorted(os.listdir(FIG)))


if __name__ == "__main__":
    main()
