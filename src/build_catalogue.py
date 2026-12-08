"""Build the full Bangladeshi product catalogue used by Stage N.

Source: medicinedb (github.com/WSAyan/medicinedb, MIT licence), an SQLite export
of the medex.com.bd Bangladeshi brand listing. Downloaded 2026-12-08.

Output: data/processed/catalogue_bd.csv, one row per (brand, generic) with
  brand, brand_clean, generic_raw, ddi_generics (" + " joined DDInter names),
  unmapped (" + " joined), n_components, form, strength, company,
  therapeutic_class, system_class

Usage:
  python -m src.build_catalogue --db data/external/medicinedb_2026-12-08/medicine.db
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3

import pandas as pd

from src.catalogue import clean_name
from src.generic_names import to_ddinter_components


def load_ddinter_names(path: str) -> set[str]:
    dd = pd.read_csv(path, usecols=["Drug_A_clean", "Drug_B_clean"])
    return set(dd["Drug_A_clean"].astype(str)) | set(dd["Drug_B_clean"].astype(str))


def build(db_path: str, ddinter_path: str) -> tuple[pd.DataFrame, dict]:
    con = sqlite3.connect(db_path)
    brands = pd.read_sql(
        """
        select b.brand_name, b.form, b.strength, g.generic_id, g.generic_name,
               c.company_name
        from brand b
        left join generic g using (generic_id)
        left join company_name c using (company_id)
        """,
        con,
    )
    ther = pd.read_sql(
        """
        select tg.generic_id, t.therapitic_name as therapeutic_class,
               s.systemic_name as system_class, p.systemic_name as system_parent
        from therapitic_generic tg
        join therapitic t using (therapitic_id)
        left join systemic s on s.systemic_id = t.therapitic_systemic_class_id
        left join systemic p on p.systemic_id = s.systemic_parent_id
        """,
        con,
    )
    con.close()
    ther = ther.sort_values(["generic_id", "therapeutic_class"]).drop_duplicates(
        "generic_id"
    )
    df = brands.merge(ther, on="generic_id", how="left")
    df = df.dropna(subset=["brand_name", "generic_name"])

    names = load_ddinter_names(ddinter_path)
    mapped = df["generic_name"].map(lambda g: to_ddinter_components(g, names))
    df["ddi_generics"] = mapped.map(lambda t: " + ".join(t[0]))
    df["unmapped"] = mapped.map(lambda t: " + ".join(t[1]))
    df["n_components"] = mapped.map(lambda t: len(t[0]))
    df["brand_clean"] = df["brand_name"].map(clean_name)
    df["system_class"] = df["system_parent"].fillna(df["system_class"])
    out = df.rename(
        columns={"brand_name": "brand", "generic_name": "generic_raw",
                 "company_name": "company"}
    )[
        ["brand", "brand_clean", "generic_raw", "ddi_generics", "unmapped",
         "n_components", "form", "strength", "company", "therapeutic_class",
         "system_class"]
    ]
    out = out[out["brand_clean"] != ""]
    out = out.sort_values(["brand_clean", "generic_raw", "form", "strength"],
                          kind="mergesort").reset_index(drop=True)

    # Brand-level ambiguity: one cleaned brand name -> several different generics.
    per_brand = out.groupby("brand_clean")["ddi_generics"].nunique()
    comps = {c for s in out["ddi_generics"] for c in s.split(" + ") if c}
    unm = {c for s in out["unmapped"] for c in s.split(" + ") if c}
    stats = {
        "rows": int(len(out)),
        "unique_brands": int(out["brand_clean"].nunique()),
        "unique_generic_strings": int(out["generic_raw"].nunique()),
        "unique_components": len(comps),
        "components_mapped_to_ddinter": len(comps - unm),
        "component_ddinter_coverage": round(len(comps - unm) / max(len(comps), 1), 4),
        "rows_fully_mapped": int((out["unmapped"] == "").sum()),
        "ambiguous_brands": int((per_brand > 1).sum()),
        "combination_rows": int((out["n_components"] > 1).sum()),
    }
    return out, stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/external/medicinedb_2026-12-08/medicine.db")
    ap.add_argument("--ddinter", default="data/processed/ddinter_cleaned.csv")
    ap.add_argument("--out", default="data/processed/catalogue_bd.csv")
    a = ap.parse_args()
    out, stats = build(a.db, a.ddinter)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    out.to_csv(a.out, index=False, encoding="utf-8")
    os.makedirs("results/tables", exist_ok=True)
    with open("results/tables/catalogue_stats.json", "w") as f:
        json.dump(stats, f, indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
