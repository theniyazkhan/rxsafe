"""Analyses added for the journal version (December 2026).

1. Severity-weight sensitivity. The main metric, severity-weighted recall (SWR),
   weights a missed Major / Moderate / Minor interaction 3 / 2 / 1. Reviewers may
   ask whether the findings depend on these weights. We recompute the propagation
   slope and the real-page SWR under two other schemes: equal weights (1/1/1,
   plain recall) and steep weights (9/3/1).

2. Baseline name matchers. The plain normaliser accepts the closest brand by
   RapidFuzz Indel similarity (fuzz.ratio) at 0.85. We compare it with three
   standard alternatives on Gemini's 600 real readings: normalised Levenshtein
   similarity, Jaro-Winkler similarity and a phonetic matcher (Metaphone codes
   compared by Indel similarity, ties broken by spelling). Every matcher accepts
   exact brand matches first, like the plain normaliser. Each is swept over
   thresholds; its threshold is then chosen on the first 464 readings (the
   tuning set of the safety-aware normaliser) to give at least the safety-aware
   normaliser's share of correct automatic matches there, and tested on the 136
   held-out readings.

3. Name-level logistic models with standard errors clustered by brand, because
   each brand is corrupted many times and its rows are not independent.

    python -m src.journal_analyses

Writes results/tables/journal_name_models.csv, journal_weights.json, journal_weights_curve.csv,
journal_baselines.json and journal_baselines_curve.csv.
"""

from __future__ import annotations

import json

import jellyfish
import numpy as np
import pandas as pd
import yaml
from rapidfuzz import fuzz, process
from rapidfuzz.distance import JaroWinkler, Levenshtein
from scipy import stats

from src.catalogue import clean_name
from src.ddi import load_ddi
from src.inject import corpus_cer, get_model
from src.metrics import alert_key
from src.normalize import CatalogueNormalizer, SafeNormalizer
from src.normalize_v2 import NormaliserV2
from src.norm_v2_eval import CAT, v1_page
from src.propagation import Context, corrupt_names, run_pass
from src.screen import screen_prescription

SCHEMES = {"equal_1_1_1": {"major": 1, "moderate": 1, "minor": 1},
           "main_3_2_1": {"major": 3, "moderate": 2, "minor": 1},
           "steep_9_3_1": {"major": 9, "moderate": 3, "minor": 1}}


def swr(reference: list[dict], predicted: list[dict], w: dict) -> float:
    ref = {alert_key(a): w.get(str(a.get("severity", "minor")).lower(), 1)
           for a in reference if a.get("alert_type") == "ddi"}
    pred = {alert_key(a) for a in predicted if a.get("alert_type") == "ddi"}
    tot = sum(ref.values())
    return sum(v for k, v in ref.items() if k in pred) / tot if tot else 1.0


def slope(x, y) -> dict:
    r = stats.linregress(x, y)
    t = stats.t.ppf(0.975, len(x) - 2)
    return {"slope": round(r.slope, 3), "se": round(r.stderr, 3),
            "ci95": [round(r.slope - t * r.stderr, 3), round(r.slope + t * r.stderr, 3)],
            "r2": round(r.rvalue ** 2, 4)}


# ----------------------------------------------------------------------------
# 1. Severity weights
# ----------------------------------------------------------------------------

def weights_simulated(cfg: dict) -> pd.DataFrame:
    """Propagation sweep (visual model) scored under each weight scheme."""
    rows = []
    model = get_model("visual")
    seed, reps = cfg["experiment"]["seed"], cfg["experiment"]["reps"]
    for pool in ("A", "B"):
        ctx = Context(cfg, pool)
        for c in cfg["experiment"]["cers"]:
            for rep in range(reps):
                rng = np.random.default_rng([seed, rep, int(round(c * 1000))])
                names = corrupt_names(ctx, c, rng, model)
                pred, log = run_pass(ctx, names, ctx.live_n)
                cer = corpus_cer(list(zip(log.gold_brand.map(clean_name), log.input.map(clean_name))))
                row = {"pool": pool, "target_cer": c, "rep": rep, "realised_cer": cer}
                for s, w in SCHEMES.items():
                    row[s] = swr(ctx.reference, pred, w)
                rows.append(row)
    return pd.DataFrame(rows)


def weights_pages(cfg: dict) -> dict:
    """Real-page SWR (39 prescriptions) under each scheme and both references."""
    lk = load_ddi(cfg["paths"]["ddinter"], include_unknown=False)
    ddi = pd.read_csv(cfg["paths"]["ddinter"])
    v2 = NormaliserV2(CAT, set(ddi.Drug_A_clean) | set(ddi.Drug_B_clean))
    ref = pd.read_csv("results/tables/pages_verified_reference.csv", keep_default_na=False)
    for col in ("g_v1", "g_v2"):
        ref[col] = ref[col].map(lambda s: s.split(" + ") if s else None)
    g = pd.read_csv("results/recognition/gemini_pages.csv", keep_default_na=False)
    full = ref.merge(g[["rx_id", "position", "vlm_text"]], on=["rx_id", "position"], how="inner")
    pages39 = sorted(full[full.g_v2.notna()].rx_id.unique())
    sub = full[full.rx_id.isin(pages39)]
    out = {"pages": len(pages39)}
    for refcol in ("g_v2", "g_v1"):
        R, P1, P2 = [], [], []
        for rid, grp in sub.groupby("rx_id"):
            R += screen_prescription(rid, sum((x or [] for x in grp[refcol]), []), lk, include_unknown_ddi=False)
            P1 += screen_prescription(rid, sum((v1_page(t) or [] for t in grp.vlm_text), []), lk,
                                      include_unknown_ddi=False)
            P2 += screen_prescription(rid, sum((v2.normalize(t)["matched_generic"] or [] for t in grp.vlm_text), []),
                                      lk, include_unknown_ddi=False)
        out[f"reference_{refcol}"] = {
            "gemini_plain": {s: round(swr(R, P1, w), 4) for s, w in SCHEMES.items()},
            "gemini_v2": {s: round(swr(R, P2, w), 4) for s, w in SCHEMES.items()}}
    return out


# ----------------------------------------------------------------------------
# 2. Baseline matchers
# ----------------------------------------------------------------------------

class Matcher:
    """Exact brand match first; otherwise the best brand under one similarity."""

    def __init__(self, base: CatalogueNormalizer, kind: str) -> None:
        self.lookup, self.brands, self.kind = base.lookup, base.brand_list, kind
        if kind == "phonetic":
            self.codes = [jellyfish.metaphone(b) for b in self.brands]

    def best(self, raw: str) -> tuple[str | None, float]:
        q = clean_name(raw)
        if not q:
            return None, 0.0
        if q in self.lookup:
            return q, 1.0
        if self.kind == "indel":
            b, sc, _ = process.extractOne(q, self.brands, scorer=fuzz.ratio)
            return b, sc / 100
        if self.kind == "levenshtein":
            b, sc, _ = process.extractOne(q, self.brands, scorer=Levenshtein.normalized_similarity)
            return b, float(sc)
        if self.kind == "jaro_winkler":
            b, sc, _ = process.extractOne(q, self.brands, scorer=JaroWinkler.normalized_similarity)
            return b, float(sc)
        qc = jellyfish.metaphone(q)
        top = process.extract(qc, self.codes, scorer=fuzz.ratio, limit=50)
        bestsc = top[0][1]
        tied = [self.brands[i] for _, sc, i in top if sc == bestsc]
        b = max(tied, key=lambda x: (fuzz.ratio(q, x), x))
        return b, bestsc / 100


def baselines() -> tuple[dict, pd.DataFrame]:
    d = pd.read_csv("results/recognition/gemini_rxhandbd.csv", keep_default_na=False)
    plain = CatalogueNormalizer(CAT, 0.85)
    gold = {g: set(plain.normalize(g)["matched_generic"] or []) for g in d.gold.unique()}
    safe = SafeNormalizer(CAT, 0.85, 0.86, 0.04, 5, True)

    def outcome(gens, g):
        if not gens:
            return "flag"
        return "correct" if set(gens) == gold[g] else "wrong"

    so = np.array([outcome(safe.normalize(r)["matched_generic"], g) for g, r in zip(d.gold, d.vlm_text)])
    tune, hold = slice(0, 464), slice(464, None)
    safe_tune_correct = float((so[tune] == "correct").mean())
    res = {"safety_aware": {
        "all_600": {k: round(float((so == k).mean()), 4) for k in ("correct", "wrong", "flag")},
        "heldout_136": {"correct_n": int((so[hold] == "correct").sum()), "wrong_n": int((so[hold] == "wrong").sum())},
        "tuning_464_correct": round(safe_tune_correct, 4)}}
    curve = []
    thresholds = np.round(np.arange(0.60, 1.0001, 0.01), 2)
    for kind in ("indel", "levenshtein", "jaro_winkler", "phonetic"):
        m = Matcher(plain, kind)
        best = [m.best(r) for r in d.vlm_text]
        exact = np.array([sc == 1.0 and b == clean_name(r) for (b, sc), r in zip(best, d.vlm_text)])
        rows = []
        for t in thresholds:
            o = np.array([outcome(plain.lookup.get(b) if b and (ex or sc >= t) else None, g)
                          for (b, sc), ex, g in zip(best, exact, d.gold)])
            row = {"matcher": kind, "threshold": float(t),
                   **{k: float((o == k).mean()) for k in ("correct", "wrong", "flag")},
                   "tune_correct": float((o[tune] == "correct").mean()),
                   "tune_wrong": float((o[tune] == "wrong").mean()),
                   "hold_correct_n": int((o[hold] == "correct").sum()),
                   "hold_wrong_n": int((o[hold] == "wrong").sum())}
            rows.append(row)
        df = pd.DataFrame(rows)
        curve.append(df)
        ok = df[df.tune_correct >= safe_tune_correct]
        pick = ok.sort_values(["tune_wrong", "threshold"], ascending=[True, False]).iloc[0] if len(ok) else None
        # wrong-drug rate at the safety-aware normaliser's correct rate on all 600 (interpolated)
        s = df.sort_values("correct")
        at = float(np.interp(res["safety_aware"]["all_600"]["correct"], s.correct.values, s.wrong.values))
        res[kind] = {
            "wrong_at_safe_correct_all600": round(at, 4),
            "chosen_on_tuning": None if pick is None else {
                "threshold": float(pick.threshold), "tune_correct": round(float(pick.tune_correct), 4),
                "tune_wrong": round(float(pick.tune_wrong), 4),
                "heldout_correct_n": int(pick.hold_correct_n), "heldout_wrong_n": int(pick.hold_wrong_n)}}
    return res, pd.concat(curve, ignore_index=True)


# ----------------------------------------------------------------------------
# 2b. Safety-aware rules on top of normalised Levenshtein similarity
# ----------------------------------------------------------------------------

def safe_levenshtein() -> dict:
    """The safety-aware rules (short-name limit, class-aware rivals, stricter
    acceptance) with normalised Levenshtein similarity in place of Indel.
    Settings chosen on the first 464 readings by the same rule as the baselines
    (fewest wrong drugs among settings at least as correct as the original
    safety-aware normaliser on those readings); tested on the last 136."""
    import itertools
    d = pd.read_csv("results/recognition/gemini_rxhandbd.csv", keep_default_na=False)
    plain = CatalogueNormalizer(CAT, 0.85)
    gold = {g: set(plain.normalize(g)["matched_generic"] or []) for g in d.gold.unique()}
    base = SafeNormalizer(CAT, 0.85, 0.86, 0.04, 5, True)
    lookup, brands, cls = base.lookup, base.brand_list, base.cls
    cache: dict = {}

    def cands(q):
        if q not in cache:
            cache[q] = process.extract(q, brands, scorer=Levenshtein.normalized_similarity,
                                       score_cutoff=0.70, limit=15)
        return cache[q]

    def norm(raw, tau, acc, margin, short):
        q = clean_name(raw)
        if not q:
            return None
        if q in lookup:
            return lookup[q]
        c = cands(q)
        if not c or c[0][1] < tau:
            return None
        best, sc, _ = c[0]
        rivals = [x for x in c[1:] if x[1] >= sc - margin and cls.get(x[0], "") != cls.get(best, "")]
        if len(q.replace(" ", "")) <= short or rivals:
            return None
        if sc < acc and sum(1 for x in c if x[1] >= tau - margin) > 1:
            return None
        return lookup[best]

    def oc(gens, g):
        return "flag" if not gens else ("correct" if set(gens) == gold[g] else "wrong")

    po = np.array([oc(plain.normalize(r)["matched_generic"], g) for g, r in zip(d.gold, d.vlm_text)])
    so = np.array([oc(base.normalize(r)["matched_generic"], g) for g, r in zip(d.gold, d.vlm_text)])
    safe_tune_correct = float((so[:464] == "correct").mean())
    grid = []
    for tau, dacc, m, sl in itertools.product([0.78, 0.80, 0.82, 0.84], [0, 0.02, 0.04], [0.02, 0.04, 0.06], [4, 5]):
        o = np.array([oc(norm(r, tau, tau + dacc, m, sl), g) for g, r in zip(d.gold, d.vlm_text)])
        grid.append({"tau": tau, "accept": round(tau + dacc, 2), "margin": m, "short_len": sl, "o": o,
                     "tc": float((o[:464] == "correct").mean()), "tw": float((o[:464] == "wrong").mean())})
    ok = [g for g in grid if g["tc"] >= safe_tune_correct]
    pick = sorted(ok, key=lambda g: (g["tw"], -g["tc"]))[0]
    o = pick["o"]
    out = {"setting": {k: pick[k] for k in ("tau", "accept", "margin", "short_len")},
           "all_600": {k: round(float((o == k).mean()), 4) for k in ("correct", "wrong", "flag")},
           "heldout_136": {"correct_n": int((o[464:] == "correct").sum()), "wrong_n": int((o[464:] == "wrong").sum())}}
    for name, sl in (("heldout_136", slice(464, None)), ("all_600", slice(None))):
        for other, oo in (("plain", po), ("safety_aware_indel", so)):
            a, b = oo[sl] == "wrong", o[sl] == "wrong"
            x, y = int((a & ~b).sum()), int((~a & b).sum())
            out[f"mcnemar_vs_{other}_{name}"] = {
                "wrong_other_only": x, "wrong_this_only": y, "wrong_both": int((a & b).sum()),
                "exact_p": float(stats.binomtest(x, x + y, 0.5).pvalue) if x + y else None}
    return out


# ----------------------------------------------------------------------------
# 3. Which names fail: logistic models with standard errors clustered by brand
# ----------------------------------------------------------------------------

def name_models() -> pd.DataFrame:
    """The same brand is corrupted many times, so its rows are not independent.
    Refit the thesis model (fail) and add one for resolving to a different drug
    (substituted), with cluster-robust standard errors by brand."""
    import glob

    import statsmodels.formula.api as smf
    rows = []
    for pool in "AB":
        run = sorted(glob.glob(f"results/runs/*_drugs_{pool}"))[-1]
        d = pd.read_csv(f"{run}/drugs.csv", keep_default_na=False).merge(
            pd.read_csv(f"{run}/neighbourhood.csv"), on="gold_brand", how="left")
        d["fail"] = (d.outcome != "correct").astype(int)
        d["substituted"] = (d.outcome == "substituted").astype(int)
        d["log_neighbours"] = np.log1p(d.neighbours_d2)
        d["cer_points"] = d.target_cer.astype(float) * 100
        d["in_catalogue"] = d["in_catalogue"].astype(int)
        terms = "name_len + log_neighbours + cer_points" + (" + in_catalogue" if d.in_catalogue.nunique() > 1 else "")
        groups = d.gold_brand.astype("category").cat.codes
        for y in ("fail", "substituted"):
            m = smf.logit(f"{y} ~ {terms}", data=d).fit(disp=0, cov_type="cluster", cov_kwds={"groups": groups})
            ci = m.conf_int()
            for k in m.params.index:
                rows.append({"pool": pool, "outcome": y, "term": k, "n": len(d), "brands": d.gold_brand.nunique(),
                             "events": int(d[y].sum()), "coef": m.params[k], "cluster_se": m.bse[k], "z": m.tvalues[k],
                             "p": m.pvalues[k], "odds_ratio": np.exp(m.params[k]),
                             "or_lo": np.exp(ci.loc[k, 0]), "or_hi": np.exp(ci.loc[k, 1])})
    return pd.DataFrame(rows)


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    name_models().to_csv("results/tables/journal_name_models.csv", index=False)
    sim = weights_simulated(cfg)
    sim.to_csv("results/tables/journal_weights_curve.csv", index=False)
    agg = sim.groupby(["pool", "target_cer"]).mean(numeric_only=True).reset_index()
    wout = {"schemes": SCHEMES, "slopes": {}, "at_cer": {}}
    for pool, gp in agg.groupby("pool"):
        for s in SCHEMES:
            wout["slopes"][f"{pool}_{s}"] = slope(gp.realised_cer.values * 100, gp[s].values * 100)
        for c in (0.05, 0.10):
            r = gp[np.isclose(gp.target_cer, c)].iloc[0]
            wout["at_cer"][f"{pool}_{int(c * 100)}pct"] = {s: round(float(r[s]), 4) for s in SCHEMES}
    wout["real_pages"] = weights_pages(cfg)
    json.dump(wout, open("results/tables/journal_weights.json", "w"), indent=1)
    bres, bcurve = baselines()
    bcurve.to_csv("results/tables/journal_baselines_curve.csv", index=False)
    bres["safety_aware_levenshtein"] = safe_levenshtein()
    json.dump(bres, open("results/tables/journal_baselines.json", "w"), indent=1)
    print(json.dumps(wout["slopes"], indent=1))
    print(json.dumps(bres, indent=1))


if __name__ == "__main__":
    main()
