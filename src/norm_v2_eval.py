"""Evaluate Stage N v2 against the earlier normalisers, on all real data available.

1. RxHandBD: Gemini's 600 readings of single handwritten names (labelled).
2. Real pages: names on the prescription pages the pharmacist verified (Part A of
   the expert form). A name he marked OK keeps the second reader's text; a name he
   corrected takes his correction; unclear names are left out. This is the
   reference for the real pages.
     a. coverage: how many verified names each normaliser turns into a generic;
     b. Gemini's page readings against the reference (pages both cover);
     c. interaction screening on those real prescriptions.

    python -m src.norm_v2_eval
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
import yaml

from src.catalogue import clean_name
from src.ddi import load_ddi
from src.metrics import score_alerts
from src.normalize import CatalogueNormalizer, SafeNormalizer
from src.normalize_v2 import NormaliserV2, clean_reading
from src.page_readings import _cer, normaliser_match
from src.screen import screen_prescription

CAT = "data/processed/catalogue_bd.csv"
PHARM = "data/validation/pharmacist_answers_final_2026-12-14.csv"
GEM_PAGES = "results/recognition/gemini_pages.csv"
CLAUDE_PAGES = "results/recognition/claude_pages_chat.csv"


def outcome(res, gold):
    if res["abstained"] or not res["matched_generic"]:
        return "flag"
    return "correct" if set(res["matched_generic"]) == gold else "wrong"


def rates(o):
    o = pd.Series(o)
    return {k: round(float((o == k).mean()), 4) for k in ("correct", "wrong", "flag")}


def v1_page(text):
    _, g = normaliser_match(pd.Series([text]), pd.Series([False]))
    return g[0].split(" + ") if g[0] else None


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    lk = load_ddi(cfg["paths"]["ddinter"], include_unknown=False)
    ddi = pd.read_csv(cfg["paths"]["ddinter"])
    names = set(ddi.Drug_A_clean) | set(ddi.Drug_B_clean)
    v2 = NormaliserV2(CAT, names)
    safe = SafeNormalizer(CAT, 0.85, 0.86, 0.04, 5, True)
    plain = CatalogueNormalizer(CAT, 0.85)
    out: dict = {}

    # 1. RxHandBD
    d = pd.read_csv("results/recognition/gemini_rxhandbd.csv", keep_default_na=False)
    gold = {g: set(plain.normalize(g)["matched_generic"] or []) for g in d.gold.unique()}
    rx1 = {}
    for nm, n in (("plain_0.85", plain), ("safe", safe), ("v2", v2)):
        o = [outcome(n.normalize(r), gold[g]) for g, r in zip(d.gold, d.vlm_text)]
        rx1[nm] = {"all_600": rates(o), "test_136": rates(o[464:])}
    out["rxhandbd"] = rx1

    # 2. real pages: pharmacist-verified reference
    p = pd.read_csv(PHARM, keep_default_na=False)
    a = p[p.part == "A"].copy()
    a["page"] = a.item.str.split(":").str[1].astype(int)
    a["position"] = pd.to_numeric(a.item.str.split(":").str[2], errors="coerce")
    a = a.dropna(subset=["position"])
    rd = a[a.field == "read"].set_index(["page", "position"]).value
    cor = a[a.field == "correct"].set_index(["page", "position"]).value
    c = pd.read_csv(CLAUDE_PAGES, keep_default_na=False)
    c["page"] = c.rx_id.str[2:].astype(int)
    c = c.set_index(["page", "position"])
    rows = []
    for k, verdict in rd.items():
        if k not in c.index:
            continue
        cr = c.loc[k]
        if str(cr.not_medicine) == "True":
            continue
        if verdict == "OK":
            ref = cr.reading.replace("?", "").strip()
        elif verdict == "No" and k in cor.index and cor[k] in ("Olonex", "Amoxicillin"):
            ref = cor[k]          # explicit corrections; "Nabumet available drug" etc. are notes
        else:
            ref = ""
        rows.append({"rx_id": f"R_{k[0]:03d}", "page": k[0], "position": int(k[1]),
                     "verdict": verdict, "claude": cr.reading, "reference": ref})
    ref = pd.DataFrame(rows)
    judged = ref[ref.verdict.isin(["OK", "No"])]
    out["pages_verified"] = {
        "pages": int(ref.page.nunique()), "medicine_names": int(len(ref)),
        "ok": int((ref.verdict == "OK").sum()), "no": int((ref.verdict == "No").sum()),
        "unclear": int((ref.verdict == "?").sum()),
        "second_reader_correct_share": round(float((judged.verdict == "OK").mean()), 4)}
    ref = ref[ref.reference != ""].copy()
    ref["g_v1"] = ref.reference.map(v1_page)
    ref["g_v2"] = ref.reference.map(lambda t: v2.normalize(t)["matched_generic"])
    ref["route_v2"] = ref.reference.map(lambda t: v2.normalize(t).get("route"))
    out["coverage_on_verified_names"] = {
        "names": int(len(ref)),
        "v1_reaches_generic": round(float(ref.g_v1.notna().mean()), 4),
        "v2_reaches_generic": round(float(ref.g_v2.notna().mean()), 4),
        "v2_routes": ref.route_v2.fillna("none").value_counts().to_dict(),
        "v1_v2_disagree": int(((ref.g_v1.notna()) & (ref.g_v2.notna()) &
                               (ref.g_v1.map(lambda x: set(x or [])) != ref.g_v2.map(lambda x: set(x or [])))).sum())}
    os.makedirs("results/tables", exist_ok=True)
    ref.assign(g_v1=ref.g_v1.map(lambda x: " + ".join(x) if x else ""),
               g_v2=ref.g_v2.map(lambda x: " + ".join(x) if x else "")).to_csv(
        "results/tables/pages_verified_reference.csv", index=False)

    # 2b. Gemini page readings against the reference
    g = pd.read_csv(GEM_PAGES, keep_default_na=False)
    m = ref.merge(g[["rx_id", "position", "vlm_text"]], on=["rx_id", "position"], how="inner")
    m = m[m.g_v2.notna()].copy()
    gold_set = m.g_v2.map(set)
    m["exact"] = m.vlm_text.map(clean_reading) == m.reference.map(clean_reading)
    m["cer"] = [_cer(clean_reading(x), clean_reading(y)) for x, y in zip(m.vlm_text, m.reference)]
    res = {"pages": int(m.page.nunique()), "names": int(len(m)),
           "exact": round(float(m.exact.mean()), 4), "cer": round(float(np.nanmean(m.cer)), 4)}
    for nm, f in (("v1", v1_page), ("v2", lambda t: v2.normalize(t)["matched_generic"])):
        o = []
        for t, gs in zip(m.vlm_text, gold_set):
            r = f(t)
            o.append("flag" if not r else "correct" if set(r) == gs else "wrong")
        m[f"out_{nm}"] = o
        res[nm] = rates(o)
    out["gemini_on_verified_pages"] = res
    m.to_csv("results/tables/pages_gemini_vs_reference.csv", index=False)

    # 2c. interaction screening on the real prescriptions (pages both cover)
    pages = sorted(m.rx_id.unique())
    full = ref.merge(g[["rx_id", "position", "vlm_text"]], on=["rx_id", "position"], how="inner")
    full = full[full.rx_id.isin(pages)]
    R, P1, P2, R1 = [], [], [], []
    for rid, grp in full.groupby("rx_id"):
        gref = sum((x or [] for x in grp.g_v2), [])
        gref1 = sum((x or [] for x in grp.g_v1), [])
        gp1 = sum((v1_page(t) or [] for t in grp.vlm_text), [])
        gp2 = sum((v2.normalize(t)["matched_generic"] or [] for t in grp.vlm_text), [])
        R += screen_prescription(rid, gref, lk, include_unknown_ddi=False)
        R1 += screen_prescription(rid, gref1, lk, include_unknown_ddi=False)
        P1 += screen_prescription(rid, gp1, lk, include_unknown_ddi=False)
        P2 += screen_prescription(rid, gp2, lk, include_unknown_ddi=False)
    n_ddi = sum(1 for x in R if x["alert_type"] == "ddi")
    sc = lambda pred: {k: round(float(v), 4) for k, v in score_alerts(R, pred, "ddi").items()  # noqa: E731
                       if k in ("recall", "precision", "swr", "major_recall", "tp", "fp", "fn")}
    out["screen_on_real_pages"] = {
        "prescriptions": len(pages), "reference_ddi_alerts": n_ddi,
        "correct_reading_v1": sc(R1), "gemini_v1": sc(P1), "gemini_v2": sc(P2)}
    with open("results/tables/norm_v2_summary.json", "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
