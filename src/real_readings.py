"""Stage R -> N on REAL recogniser output (no simulation).

Each Gemini reading of an RxHandBD medicine-name crop is passed through the live
normaliser; the result is compared with what the correct (gold) name resolves to.

    python -m src.real_readings --pred results/recognition/gemini_rxhandbd.csv
Writes results/tables/real_readings_outcomes.csv and real_readings_summary.json.
"""

from __future__ import annotations

import argparse
import json

import pandas as pd
import yaml

from src.catalogue import clean_name
from src.normalize import CatalogueNormalizer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", default="results/recognition/gemini_rxhandbd.csv")
    a = ap.parse_args()
    cfg = yaml.safe_load(open("config.yaml"))
    n = CatalogueNormalizer(cfg["paths"]["catalogue_bd"], cfg["normalize"]["threshold"])
    cat = pd.read_csv(cfg["paths"]["catalogue_bd"], keep_default_na=False)
    cls = cat.groupby("brand_clean")["system_class"].first()
    d = pd.read_csv(a.pred, keep_default_na=False)
    rows = []
    for g, v in zip(d["gold"], d["vlm_text"]):
        gold = n.normalize(g)
        pred = n.normalize(v)
        gg, pg = set(gold["matched_generic"] or []), set(pred["matched_generic"] or [])
        exact = clean_name(g) == clean_name(v)
        if pred["abstained"]:
            out = "abstain"
        elif pg == gg:
            out = "correct"
        else:
            out = "substituted"
        rows.append({"gold": g, "gemini_read": v, "read_exactly": exact,
                     "resolved_brand": pred["matched_brand"],
                     "gold_generic": " + ".join(sorted(gg)),
                     "resolved_generic": " + ".join(sorted(pg)),
                     "outcome": out,
                     "class_switch": out == "substituted" and
                     cls.get(clean_name(g), "") != cls.get(pred["matched_brand"] or "", "")})
    df = pd.DataFrame(rows)
    df.to_csv("results/tables/real_readings_outcomes.csv", index=False)
    wrong = df[~df.read_exactly]
    s = {
        "n": len(df),
        "read_exactly": float(df.read_exactly.mean()),
        "resolved_correct": float((df.outcome == "correct").mean()),
        "abstain": float((df.outcome == "abstain").mean()),
        "substituted": float((df.outcome == "substituted").mean()),
        "misreads": len(wrong),
        "misreads_repaired_by_normaliser": float((wrong.outcome == "correct").mean()) if len(wrong) else None,
        "misreads_dropped": float((wrong.outcome == "abstain").mean()) if len(wrong) else None,
        "misreads_to_other_drug": float((wrong.outcome == "substituted").mean()) if len(wrong) else None,
        "substitutions_switching_system_class": float(df[df.outcome == "substituted"].class_switch.mean())
        if (df.outcome == "substituted").any() else None,
    }
    json.dump(s, open("results/tables/real_readings_summary.json", "w"), indent=2)
    print(json.dumps(s, indent=2))
    print(df[df.outcome == "substituted"][["gold", "gemini_read", "resolved_brand",
          "gold_generic", "resolved_generic"]].drop_duplicates().head(20).to_string())


if __name__ == "__main__":
    main()
