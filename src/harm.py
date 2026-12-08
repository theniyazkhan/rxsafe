"""Clinical consequence of each misread: from "abracadabra -> abmcadabra" to harm.

For every medicine name that the pipeline resolved to a DIFFERENT real drug
(outcome == "substituted" in a drugs_* run), work out what that substitution
does inside its own prescription:

  * therapeutic switch: intended vs. dispensed system class (catalogue)
  * interactions LOST: graded DDIs between the intended drug and the rest of
    the prescription that the screen no longer sees (missed alerts)
  * interactions ADDED: graded DDIs between the wrong drug and the rest of
    the prescription (a real risk if that wrong drug were dispensed)
  * omission: the intended drug's own therapy is not given at all

Outputs
  results/tables/harm_substitutions_<pool>.csv   one row per (gold brand, misread
                                                  resolution), with frequency
  results/tables/harm_summary.csv                 rates per pool and CER
  docs/pharmacist/02_misread_risk_review.csv      top pairs for pharmacist rating

    python -m src.harm
"""

from __future__ import annotations

import glob
import os

import pandas as pd
import yaml

from src.catalogue import clean_name
from src.ddi import get_interaction, load_ddi

RANK = {"major": 3, "moderate": 2, "minor": 1}


def _gens(s: str) -> list[str]:
    return [g for g in str(s).split(" + ") if g]


def analyse(pool: str, lookup, cls: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    runs = sorted(glob.glob(f"results/runs/*_drugs_{pool}"))
    log = pd.read_csv(f"{runs[-1]}/drugs.csv", keep_default_na=False)
    gold_by_rx = (log[(log.rep == 0) & (log.target_cer == log.target_cer.min())]
                  .groupby("rx_id")
                  .apply(lambda g: list(zip(g.position, g.gold_generic)),
                         include_groups=False))
    subs = log[log.outcome == "substituted"].copy()
    rows = []
    for r in subs.itertuples():
        others = [g for pos, gg in gold_by_rx.get(r.rx_id, [])
                  if pos != r.position for g in _gens(gg)]
        intended, wrong = _gens(r.gold_generic), _gens(r.pred_generic)
        lost = [(a, b, get_interaction(a, b, lookup, include_unknown=False))
                for a in intended for b in others]
        added = [(a, b, get_interaction(a, b, lookup, include_unknown=False))
                 for a in wrong for b in others]
        lost = [x for x in lost if x[2]]
        added = [x for x in added if x[2]]
        c_int = cls.get(clean_name(r.gold_brand), "unknown")
        c_wrong = cls.get(clean_name(r.matched_brand), "unknown")
        if clean_name(r.matched_brand) == clean_name(r.gold_brand):
            source = "catalogue_parse"      # same brand, generic strings disagree
        elif clean_name(r.input) == clean_name(r.gold_brand):
            source = "normalisation"        # read correctly, brand missing -> fuzzy hit
        else:
            source = "recognition"          # misread string resolved to another brand
        rows.append({
            "pool": pool, "error_source": source, "target_cer": r.target_cer, "rep": r.rep,
            "rx_id": r.rx_id, "gold_brand": r.gold_brand, "misread_as": r.input,
            "resolved_brand": r.matched_brand, "intended_generic": r.gold_generic,
            "dispensed_generic": r.pred_generic,
            "intended_class": c_int, "dispensed_class": c_wrong,
            "class_switch": c_int != c_wrong,
            "n_lost": len(lost), "n_added": len(added),
            "max_added": max((RANK[s] for *_, s in added), default=0),
            "max_lost": max((RANK[s] for *_, s in lost), default=0),
            "added_pairs": "; ".join(f"{a}+{b} ({s})" for a, b, s in added),
            "lost_pairs": "; ".join(f"{a}+{b} ({s})" for a, b, s in lost),
        })
    ev = pd.DataFrame(rows)
    ev_all = ev
    ev = ev[ev.error_source != "catalogue_parse"]
    summ = (log.groupby("target_cer").size().rename("names").to_frame()
            .join(ev.groupby("target_cer").agg(
                substitutions=("rx_id", "size"),
                class_switch=("class_switch", "mean"),
                adds_major=("max_added", lambda s: (s == 3).mean()),
                adds_any=("n_added", lambda s: (s > 0).mean()),
                loses_major=("max_lost", lambda s: (s == 3).mean()))))
    summ["substitution_rate"] = summ["substitutions"] / summ["names"]
    summ.insert(0, "pool", pool)
    return ev_all, summ.reset_index()


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    lookup = load_ddi(cfg["paths"]["ddinter"], include_unknown=False)
    cat = pd.read_csv(cfg["paths"]["catalogue_bd"], keep_default_na=False)
    cls = cat.groupby("brand_clean")["system_class"].first()
    os.makedirs("results/tables", exist_ok=True)
    os.makedirs("docs/pharmacist", exist_ok=True)
    summaries, review = [], []
    for pool in "AB":
        ev, summ = analyse(pool, lookup, cls)
        summaries.append(summ)
        ev = ev[ev.error_source != "catalogue_parse"]
        pairs = (ev.groupby(["error_source", "gold_brand", "intended_generic", "resolved_brand",
                             "dispensed_generic", "intended_class", "dispensed_class"])
                 .agg(times_seen=("rx_id", "size"),
                      example_misreading=("misread_as", "first"),
                      share_adding_interaction=("n_added", lambda s: (s > 0).mean()),
                      example_added=("added_pairs", lambda s: next((x for x in s if x), "")),
                      example_lost=("lost_pairs", lambda s: next((x for x in s if x), "")))
                 .reset_index().sort_values("times_seen", ascending=False))
        pairs.insert(0, "pool", pool)
        pairs.to_csv(f"results/tables/harm_substitutions_{pool}.csv", index=False)
        review.append(pairs)
    pd.concat(summaries).to_csv("results/tables/harm_summary.csv", index=False)
    rv = pd.concat(review)
    rv = rv[rv.intended_generic != rv.dispensed_generic]
    rv = pd.concat([
        rv[rv.error_source == "recognition"].sort_values("times_seen", ascending=False).head(40),
        rv[rv.error_source == "normalisation"].sort_values("times_seen", ascending=False).head(20),
    ])
    out = rv[["error_source", "gold_brand", "intended_generic", "example_misreading", "resolved_brand",
              "dispensed_generic", "times_seen", "example_added", "example_lost"]].copy()
    for c in ["plausible_human_misread_Y_N", "harm_if_dispensed_0to4",
              "harm_type", "pharmacist_notes"]:
        out[c] = ""
    out.to_csv("docs/pharmacist/02_misread_risk_review.csv", index=False)
    print(pd.concat(summaries).round(3).to_string())


if __name__ == "__main__":
    main()
