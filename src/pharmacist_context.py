"""Add prescription and patient context to pharmacist sheets 02 and 06.

The pharmacist cannot rate harm from a brand swap alone: it depends on why the
drug was prescribed and what else the patient takes. This script adds, per row:

  intended_used_for / dispensed_used_for   main indications (medicinedb)
  example_prescription                     the drugs on one simulated prescription
                                           where this swap happened (sheet 02) or
                                           that contains the written brand (sheet 06)
  harm_worst_case_0to4, patient_factors    for patient-dependent harm

Writes docs/pharmacist/02_misread_risk_review_v2.csv and 06_gemini_misread_review_v2.csv.

    python -m src.pharmacist_context
"""

from __future__ import annotations

import glob
import re
import sqlite3

import pandas as pd

from src.catalogue import clean_name

DB = "data/external/medicinedb_2026-12-08/medicine.db"


def used_for_lookup():
    con = sqlite3.connect(DB)
    rows = con.execute("select b.brand_name, g.indication from brand b "
                       "join generic g on g.generic_id = b.generic_id").fetchall()
    out = {}
    for brand, ind in rows:
        key = clean_name(brand)
        if key in out or not ind:
            continue
        text = re.sub(r"<[^>]+>", " ", ind)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > 140:
            text = text[:140].rsplit(" ", 1)[0] + " …"
        out[key] = text
    return out


def generic_lookup():
    """Indication by generic name, for brands missing from the catalogue."""
    con = sqlite3.connect(DB)
    out = {}
    for name, ind in con.execute("select generic_name, indication from generic"):
        if not ind:
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ind)).strip()
        if len(text) > 140:
            text = text[:140].rsplit(" ", 1)[0] + " …"
        out.setdefault(name.strip().lower(), text)
    return out


SYN = {"acetylsalicylic acid": "aspirin", "acetaminophen": "paracetamol"}


def use_of(brand, generic, used, gen):
    hit = used.get(clean_name(brand), "")
    if hit:
        return hit
    first = str(generic).split(" + ")[0].strip().lower()
    first = SYN.get(first, first)
    return gen.get(first, next((v for k, v in gen.items() if k.startswith(first)), "")) if first else ""


def load_runs():
    logs = []
    for pool in "AB":
        run = sorted(glob.glob(f"results/runs/*_drugs_{pool}"))[-1]
        d = pd.read_csv(f"{run}/drugs.csv", keep_default_na=False)
        d["pool"] = pool
        logs.append(d)
    return pd.concat(logs, ignore_index=True)


def describe_rx(log, pool, rx_id, rep, cer, mark=None, read_as=None):
    rx = log[(log.pool == pool) & (log.rx_id == rx_id) & (log.rep == rep)
             & (log.target_cer == cer)].sort_values("position")
    parts = []
    for r in rx.itertuples():
        item = f"{r.gold_brand} ({r.gold_generic})"
        if mark is not None and r.position == mark:
            item = f"[{item} READ AS {read_as}]"
        parts.append(item)
    return "; ".join(parts)


def main() -> None:
    used = used_for_lookup()
    gen = generic_lookup()
    log = load_runs()
    log["gb"] = log.gold_brand.map(clean_name)
    log["mb"] = log.matched_brand.map(clean_name)
    subs = log[log.outcome == "substituted"]
    base = log[log.target_cer == log.target_cer.min()]
    rating = ["plausible_human_misread_Y_N", "harm_if_dispensed_0to4", "harm_worst_case_0to4",
              "harm_type", "patient_factors", "pharmacist_notes"]

    # ---- sheet 02: the prescription where the swap happened ----
    s2 = pd.read_csv("docs/pharmacist/02_misread_risk_review.csv", keep_default_na=False)
    ex = []
    for r in s2.itertuples():
        hit = subs[(subs.gb == clean_name(r.gold_brand)) & (subs.mb == clean_name(r.resolved_brand))]
        if hit.empty:
            ex.append("")
            continue
        h = hit.iloc[0]
        ex.append(describe_rx(log, h.pool, h.rx_id, h.rep, h.target_cer, h.position,
                              f"{h.matched_brand} = {h.pred_generic}"))
    s2.insert(s2.columns.get_loc("dispensed_generic") + 1, "dispensed_used_for",
              s2.resolved_brand.map(lambda b: used.get(clean_name(b), "")))
    s2.insert(s2.columns.get_loc("intended_generic") + 1, "intended_used_for",
              [use_of(b, g, used, gen) for b, g in zip(s2.gold_brand, s2.intended_generic)])
    s2["example_prescription"] = ex
    for c in rating:
        if c not in s2: s2[c] = ""
    s2 = s2[[c for c in s2.columns if c not in rating + ["pharmacist_notes"]] + rating]
    s2.to_csv("docs/pharmacist/02_misread_risk_review_v2.csv", index=False)

    # ---- sheet 06: a simulated prescription that contains the written brand ----
    s6 = pd.read_csv("docs/pharmacist/06_gemini_misread_review.csv", keep_default_na=False)
    ex = []
    for r in s6.itertuples():
        hit = base[(base.gb == clean_name(r.written_brand)) & (base.rep == 0)]
        if hit.empty:
            ex.append("")
            continue
        h = hit.iloc[0]
        ex.append(describe_rx(log, h.pool, h.rx_id, 0, h.target_cer, h.position,
                              f"{r.resolved_brand} = {r.dispensed_generic}"))
    s6.insert(s6.columns.get_loc("intended_generic") + 1, "intended_used_for",
              [use_of(b, g, used, gen) for b, g in zip(s6.written_brand, s6.intended_generic)])
    s6.insert(s6.columns.get_loc("dispensed_generic") + 1, "dispensed_used_for",
              s6.resolved_brand.map(lambda b: used.get(clean_name(b), "")))
    s6["example_prescription"] = ex
    for c in rating:
        if c not in s6: s6[c] = ""
    s6 = s6[[c for c in s6.columns if c not in rating + ["pharmacist_notes"]] + rating]
    s6.to_csv("docs/pharmacist/06_gemini_misread_review_v2.csv", index=False)

    for name, d in (("02", s2), ("06", s6)):
        print(f"sheet {name}: {len(d)} rows; with prescription {int((d.example_prescription != '').sum())}; "
              f"with intended use {int((d.intended_used_for != '').sum())}; "
              f"with dispensed use {int((d.dispensed_used_for != '').sum())}")
    print(s6[["written_brand", "intended_used_for", "resolved_brand", "dispensed_used_for"]].head(4).to_string(index=False))
    print(s6.example_prescription.iloc[0])


if __name__ == "__main__":
    main()
