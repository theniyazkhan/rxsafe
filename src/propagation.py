"""Core experiments: propagation sweep, R/N decomposition, token control, drug-level failure.

All runs are deterministic given the seed. Each experiment writes CSVs into a
run folder results/runs/<run_id>/ and appends a row to results/runs/index.csv.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from rapidfuzz.distance import Levenshtein

from src.catalogue import clean_name
from src.ddi import load_ddi
from src.inject import ConfusionModel, corpus_cer, corrupt, get_model
from src.metrics import score_alerts
from src.normalize import CatalogueNormalizer, ExactNormalizer
from src.screen import ANTIMICROBIAL_CLASSES, screen_prescription


# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

class Context:
    """Loaded knowledge layer + prescriptions, shared by all experiments."""

    def __init__(self, cfg: dict[str, Any], pool: str = "A") -> None:
        p = cfg["paths"]
        self.cfg = cfg
        self.pool = pool
        self.include_unknown = bool(cfg["screen"].get("include_unknown", False))
        self.poly_threshold = int(cfg["screen"]["polypharmacy_threshold"])
        self.lookup = load_ddi(p["ddinter"], include_unknown=self.include_unknown)
        drugs = pd.read_csv(p["rx_drugs"], keep_default_na=False)
        self.drugs = drugs[drugs["rx_id"].str.startswith(pool + "_")].copy()
        self.rx_ids = sorted(self.drugs["rx_id"].unique())
        gold_map = {
            r.raw_string: [g for g in r.gold_generic.split(" + ") if g]
            for r in self.drugs.itertuples()
        }
        self.gold_map = gold_map
        # live N: full catalogue (gold-list brands missing from it stay missing)
        self.live_n = CatalogueNormalizer(p["catalogue_bd"], cfg["normalize"]["threshold"])
        # gold N: exact lookup that knows the true generic of every brand
        exact = dict(self.live_n.lookup)
        exact.update({clean_name(k): v for k, v in gold_map.items()})
        self.gold_n = ExactNormalizer(exact)
        self.reference = self.screen({r: self._gold_generics(r) for r in self.rx_ids})

    def _gold_generics(self, rx_id: str) -> list[str]:
        sub = self.drugs[self.drugs["rx_id"] == rx_id]
        return [g for s in sub["raw_string"] for g in self.gold_map[s]]

    def screen(self, generics_by_rx: dict[str, list[str]]) -> list[dict]:
        alerts: list[dict] = []
        for rx, gens in generics_by_rx.items():
            alerts.extend(screen_prescription(
                rx, gens, self.lookup, polypharmacy_threshold=self.poly_threshold,
                include_unknown_ddi=self.include_unknown))
        return alerts


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "src"],
                               capture_output=True, text=True).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def new_run(name: str) -> str:
    rid = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + name
    path = os.path.join("results", "runs", rid)
    os.makedirs(path, exist_ok=True)
    return path


def log_run(run_dir: str, script: str, seed: int, config: str, result: str) -> None:
    idx = os.path.join("results", "runs", "index.csv")
    new = not os.path.exists(idx)
    with open(idx, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_id", "date", "script", "git_commit", "seed",
                        "config_file", "output_folder", "one_line_result"])
        w.writerow([os.path.basename(run_dir), datetime.now().date().isoformat(),
                    script, _git_commit(), seed, config, run_dir, result])


# ----------------------------------------------------------------------------
# One pass through Stage N + Stage S
# ----------------------------------------------------------------------------

def run_pass(ctx: Context, names: dict[tuple[str, int], str], normalizer
             ) -> tuple[list[dict], pd.DataFrame]:
    """Normalise every (rx_id, position) string, screen, return alerts + drug log."""
    rows = []
    gens_by_rx: dict[str, list[str]] = {r: [] for r in ctx.rx_ids}
    for r in ctx.drugs.itertuples():
        key = (r.rx_id, r.position)
        text = names[key]
        res = normalizer.normalize(text)
        pred = res["matched_generic"] or []
        gens_by_rx[r.rx_id].extend(pred)
        gold = ctx.gold_map[r.raw_string]
        if res["abstained"]:
            outcome = "abstain"
        elif set(pred) == set(gold):
            outcome = "correct"
        else:
            outcome = "substituted"
        rows.append({"rx_id": r.rx_id, "position": r.position,
                     "gold_brand": r.raw_string, "input": text,
                     "name_cer": Levenshtein.distance(clean_name(r.raw_string),
                                                      clean_name(text))
                     / max(len(clean_name(r.raw_string)), 1),
                     "matched_brand": res["matched_brand"],
                     "pred_generic": " + ".join(pred),
                     "gold_generic": " + ".join(gold), "outcome": outcome})
    return ctx.screen(gens_by_rx), pd.DataFrame(rows)


def summarise(ctx: Context, pred: list[dict], log: pd.DataFrame) -> dict:
    ddi = score_alerts(ctx.reference, pred, "ddi")
    amr = score_alerts(ctx.reference, pred, "antimicrobial")
    poly = score_alerts(ctx.reference, pred, "polypharmacy")
    # antimicrobial *presence* per prescription
    gold_has = {r: any(g in ANTIMICROBIAL_CLASSES for g in ctx._gold_generics(r))
                for r in ctx.rx_ids}
    pred_gens = log.groupby("rx_id")["pred_generic"].agg(
        lambda s: {g for x in s for g in x.split(" + ") if g})
    pred_has = {r: any(g in ANTIMICROBIAL_CLASSES for g in pred_gens.get(r, set()))
                for r in ctx.rx_ids}
    pos = [r for r in ctx.rx_ids if gold_has[r]]
    amr_presence_recall = (np.mean([pred_has[r] for r in pos]) if pos else np.nan)
    return {
        "ddi_recall": ddi["recall"], "ddi_precision": ddi["precision"],
        "ddi_f1": ddi["f1"], "ddi_swr": ddi["swr"],
        "ddi_major_recall": ddi["major_recall"],
        "ddi_n_ref": ddi["n_ref"], "ddi_fp": ddi["fp"],
        "amr_pair_recall": amr["recall"], "amr_presence_recall": amr_presence_recall,
        "poly_recall": poly["recall"], "poly_precision": poly["precision"],
        "name_correct": float((log["outcome"] == "correct").mean()),
        "name_abstain": float((log["outcome"] == "abstain").mean()),
        "name_substituted": float((log["outcome"] == "substituted").mean()),
        "realised_name_cer": corpus_cer(
            list(zip(log["gold_brand"].map(clean_name), log["input"].map(clean_name)))),
    }


def corrupt_names(ctx: Context, cer: float, rng: np.random.Generator,
                  model: ConfusionModel) -> dict[tuple[str, int], str]:
    return {(r.rx_id, r.position): corrupt(r.raw_string, cer, rng, model)
            for r in ctx.drugs.itertuples()}


def clean_names(ctx: Context) -> dict[tuple[str, int], str]:
    return {(r.rx_id, r.position): r.raw_string for r in ctx.drugs.itertuples()}


# ----------------------------------------------------------------------------
# Experiments
# ----------------------------------------------------------------------------

def propagation(ctx: Context, cers: list[float], reps: int, models: list[str],
                seed: int) -> pd.DataFrame:
    """Sweep CER x repetitions x corruption model through live N + S."""
    rows = []
    for m in models:
        model = get_model(m)
        for c in cers:
            for rep in range(reps):
                rng = np.random.default_rng([seed, rep, int(round(c * 1000))])
                names = corrupt_names(ctx, c, rng, model)
                pred, log = run_pass(ctx, names, ctx.live_n)
                rows.append({"pool": ctx.pool, "model": m, "target_cer": c,
                             "rep": rep, **summarise(ctx, pred, log)})
    return pd.DataFrame(rows)


def decomposition(ctx: Context, cers: list[float], reps: int, model_name: str,
                  seed: int) -> pd.DataFrame:
    """Four configurations: (gold|live R) x (gold|live N)."""
    model = get_model(model_name)
    rows = []
    gold_names = clean_names(ctx)
    for c in cers:
        for rep in range(reps):
            rng = np.random.default_rng([seed, rep, int(round(c * 1000)), 7])
            live_names = corrupt_names(ctx, c, rng, model)
            for r_lab, names in (("gold", gold_names), ("live", live_names)):
                for n_lab, norm in (("gold", ctx.gold_n), ("live", ctx.live_n)):
                    pred, log = run_pass(ctx, names, norm)
                    rows.append({"pool": ctx.pool, "target_cer": c, "rep": rep,
                                 "R": r_lab, "N": n_lab,
                                 **summarise(ctx, pred, log)})
    return pd.DataFrame(rows)


def control(ctx: Context, cers: list[float], reps: int, model_name: str,
            seed: int) -> pd.DataFrame:
    """Corrupt medicine names only vs. non-medicine tokens only.

    Reports aggregate token-level CER over the whole prescription line, the
    quantity recognition papers report, next to safety metrics.
    """
    model = get_model(model_name)
    rows = []
    tok_cols = ["form_token", "strength_token", "dose_token", "duration_token"]
    for target in ("medicine", "other"):
        for c in cers:
            for rep in range(reps):
                rng = np.random.default_rng([seed, rep, int(round(c * 1000)), 11])
                names: dict[tuple[str, int], str] = {}
                pairs = []
                for r in ctx.drugs.itertuples():
                    toks = [getattr(r, t) for t in tok_cols]
                    if target == "medicine":
                        name = corrupt(r.raw_string, c, rng, model)
                        new_toks = toks
                    else:
                        name = r.raw_string
                        new_toks = [corrupt(t, c, rng, model) for t in toks]
                    names[(r.rx_id, r.position)] = name
                    ref_line = " ".join([toks[0], r.raw_string, *toks[1:]])
                    hyp_line = " ".join([new_toks[0], name, *new_toks[1:]])
                    pairs.append((ref_line, hyp_line))
                pred, log = run_pass(ctx, names, ctx.live_n)
                s = summarise(ctx, pred, log)
                rows.append({"pool": ctx.pool, "corrupted": target, "target_cer": c,
                             "rep": rep, "line_cer": corpus_cer(pairs),
                             "line_char_acc": 1 - corpus_cer(pairs), **s})
    return pd.DataFrame(rows)


def drug_failures(ctx: Context, cer_levels: list[float], reps: int,
                  model_name: str, seed: int) -> pd.DataFrame:
    """Per-drug outcome log at fixed CERs, joined with drug-level predictors."""
    model = get_model(model_name)
    logs = []
    for c in cer_levels:
        for rep in range(reps):
            rng = np.random.default_rng([seed, rep, int(round(c * 1000)), 13])
            names = corrupt_names(ctx, c, rng, model)
            _, log = run_pass(ctx, names, ctx.live_n)
            log["target_cer"] = c
            log["rep"] = rep
            logs.append(log)
    return pd.concat(logs, ignore_index=True)


def neighbourhood(ctx: Context) -> pd.DataFrame:
    """Orthographic neighbours of each gold brand inside the catalogue."""
    from rapidfuzz import process as rfp
    brands = sorted(ctx.gold_map)
    cat = ctx.live_n.brand_list
    q = [clean_name(b) for b in brands]
    dist = rfp.cdist(q, cat, scorer=Levenshtein.distance, workers=-1)
    rows = []
    for i, b in enumerate(brands):
        d = dist[i]
        self_in = q[i] in ctx.live_n.lookup
        rows.append({"gold_brand": b, "name_len": len(q[i]),
                     "in_catalogue": self_in,
                     "neighbours_d1": int((d == 1).sum()),
                     "neighbours_d2": int(((d >= 1) & (d <= 2)).sum())})
    return pd.DataFrame(rows)


def save(df: pd.DataFrame, run_dir: str, name: str) -> str:
    path = os.path.join(run_dir, name)
    df.to_csv(path, index=False)
    return path


def write_meta(run_dir: str, meta: dict) -> None:
    with open(os.path.join(run_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2, default=str)
