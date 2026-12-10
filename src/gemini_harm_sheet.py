"""Pharmacist sheet 06: the real Gemini misreads that resolved to a different drug.

Sheet 02 comes from simulated (injected) recognition errors. This sheet lists the
substitutions Gemini actually produced on the 600 RxHandBD crops, so the harm
ratings attach to real errors.

    python -m src.gemini_harm_sheet
"""

from __future__ import annotations

import pandas as pd
import yaml

from src.catalogue import clean_name

OUT = "docs/pharmacist/06_gemini_misread_review.csv"


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    cat = pd.read_csv(cfg["paths"]["catalogue_bd"], keep_default_na=False)
    cls = cat.groupby("brand_clean")["system_class"].first()
    r = pd.read_csv("results/tables/real_readings_outcomes.csv", keep_default_na=False)
    s = r[r.outcome == "substituted"].copy()
    s["intended_class"] = s.gold.map(lambda b: cls.get(clean_name(b), "unknown"))
    s["dispensed_class"] = s.resolved_brand.map(lambda b: cls.get(clean_name(b), "unknown"))
    sheet2 = pd.read_csv("docs/pharmacist/02_misread_risk_review.csv", keep_default_na=False)
    seen = set(zip(sheet2.gold_brand.map(clean_name), sheet2.resolved_brand.map(clean_name)))
    out = (s.groupby(["gold", "gold_generic", "resolved_brand", "resolved_generic",
                      "intended_class", "dispensed_class"])
           .agg(gemini_read=("gemini_read", "first"), times_seen=("gold", "size"))
           .reset_index()
           .sort_values(["times_seen", "gold"], ascending=[False, True]))
    out["also_in_sheet_02"] = [("Y" if (clean_name(a), clean_name(b)) in seen else "N")
                               for a, b in zip(out.gold, out.resolved_brand)]
    out = out.rename(columns={"gold": "written_brand", "gold_generic": "intended_generic",
                              "resolved_generic": "dispensed_generic"})
    out = out[["written_brand", "intended_generic", "gemini_read", "resolved_brand",
               "dispensed_generic", "intended_class", "dispensed_class", "times_seen",
               "also_in_sheet_02"]]
    for c in ["plausible_human_misread_Y_N", "harm_if_dispensed_0to4", "harm_type",
              "pharmacist_notes"]:
        out[c] = ""
    out.to_csv(OUT, index=False)
    print(f"{len(out)} pairs ({int(out.times_seen.sum())} readings) -> {OUT}")
    print(out.iloc[:, :7].head(12).to_string(index=False))


if __name__ == "__main__":
    main()
