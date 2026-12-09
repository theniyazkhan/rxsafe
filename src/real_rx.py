"""Prescriptions built from REAL recogniser readings (no simulated errors).

Pool R: brands that appear in the Gemini RxHandBD run and whose correct name
resolves to DDInter-mapped generics. Each simulated prescription (audit-matched
size, as in make_rx) draws brands from pool R; each drug occurrence is then
replaced by one of Gemini's actual readings of a crop of that brand, sampled
with replacement. Stage N + S run on those readings and are scored against the
clean-name reference. Repeated with 10 seeds.

    python -m src.real_rx
Writes results/tables/real_rx_summary.csv, real_rx_missed_major.csv,
real_rx_false_alerts.csv.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yaml

from src.catalogue import clean_name
from src.ddi import load_ddi
from src.metrics import score_alerts
from src.normalize import CatalogueNormalizer
from src.screen import screen_prescription


def main(n_rx: int = 500, reps: int = 10, seed: int = 42) -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    lk = load_ddi(cfg["paths"]["ddinter"], include_unknown=False)
    norm = CatalogueNormalizer(cfg["paths"]["catalogue_bd"], cfg["normalize"]["threshold"])
    d = pd.read_csv("results/recognition/gemini_rxhandbd.csv", keep_default_na=False)
    d["brand"] = d["gold"].map(clean_name)
    gold_gen = {b: norm.normalize(b)["matched_generic"] for b in d["brand"].unique()}
    keep = [b for b, g in gold_gen.items() if g]
    readings = {b: d.loc[d.brand == b, "vlm_text"].tolist() for b in keep}
    print(f"pool R: {len(keep)} brands, {sum(map(len, readings.values()))} real readings")
    rows, missed, false = [], [], []
    for rep in range(reps):
        rng = np.random.default_rng([seed, rep])
        ref, pred, rx_ids = [], [], []
        n_read_wrong = n_sub = n_abst = n_drugs = 0
        for i in range(n_rx):
            rid = f"R{rep}_{i:03d}"
            k = int(np.clip(1 + rng.poisson(4.06), 1, 10))
            picks = rng.choice(len(keep), size=min(k, len(keep)), replace=False)
            g_all, p_all = [], []
            for j in picks:
                b = keep[j]
                r = readings[b][rng.integers(len(readings[b]))]
                res = norm.normalize(r)
                pg = res["matched_generic"] or []
                g_all += gold_gen[b]
                p_all += pg
                n_drugs += 1
                n_read_wrong += clean_name(r) != b
                n_abst += res["abstained"]
                n_sub += (not res["abstained"]) and set(pg) != set(gold_gen[b])
            ref += screen_prescription(rid, g_all, lk, include_unknown_ddi=False)
            pred += screen_prescription(rid, p_all, lk, include_unknown_ddi=False)
            rx_ids.append(rid)
        s = score_alerts(ref, pred, "ddi")
        rows.append({"rep": rep, "names_misread": n_read_wrong / n_drugs,
                     "names_dropped": n_abst / n_drugs, "names_wrong_drug": n_sub / n_drugs,
                     **{k: s[k] for k in ("n_ref", "tp", "fp", "fn", "recall", "precision",
                                          "swr", "major_recall")}})
        if rep == 0:
            def ddi(al):
                return {(a["rx_id"], min(a["drug_a"], a["drug_b"]), max(a["drug_a"], a["drug_b"])): a["severity"]
                        for a in al if a["alert_type"] == "ddi"}
            R, P = ddi(ref), ddi(pred)
            missed = [{"rx_id": k[0], "drug_a": k[1], "drug_b": k[2], "severity": v}
                      for k, v in R.items() if k not in P and v == "major"]
            false = [{"rx_id": k[0], "drug_a": k[1], "drug_b": k[2], "severity": v}
                     for k, v in P.items() if k not in R]
    t = pd.DataFrame(rows)
    t.to_csv("results/tables/real_rx_runs.csv", index=False)
    summ = t.drop(columns="rep").agg(["mean", "std"]).T.round(3)
    summ.to_csv("results/tables/real_rx_summary.csv")
    pd.DataFrame(missed).to_csv("results/tables/real_rx_missed_major.csv", index=False)
    pd.DataFrame(false).to_csv("results/tables/real_rx_false_alerts.csv", index=False)
    print(summ)
    m = pd.DataFrame(missed)
    f = pd.DataFrame(false)
    if len(m):
        print("\nmost often missed MAJOR pairs (rep 0):")
        print(m.groupby(["drug_a", "drug_b"]).size().sort_values(ascending=False).head(8))
    if len(f):
        print("\nfalse alerts (rep 0) by severity:", f.severity.value_counts().to_dict())
        print(f.groupby(["drug_a", "drug_b", "severity"]).size().sort_values(ascending=False).head(8))


if __name__ == "__main__":
    main()
