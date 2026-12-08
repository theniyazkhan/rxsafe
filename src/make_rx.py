"""Generate the simulated prescription set used by the propagation experiments.

No public Bangladeshi dataset ships transcribed drug lists per prescription
(the 200-image Mendeley set has medicine-name boxes but no text). Until the
200 pages are transcribed (see src/recognize.py), the controlled experiments run
on simulated prescriptions whose shape matches published Bangladeshi audits:
mean ~5 drugs per prescription (Biswas et al. 2014: 5.06; Sultana et al.
2015: 4.89).

Two pools:
  A  "gold":       brands from data/processed/gold_brands.csv (common outpatient
                   brands, hand-verified generics). Primary condition.
  B  "catalogue":  oral-form brands sampled from catalogue_bd.csv whose generics
                   all map to DDInter. Robustness condition; reference generics
                   come from the catalogue itself, so Stage N on clean names
                   is near perfect and recognition error is isolated.

Each drug line also carries non-medicine tokens (form, strength, dose,
duration) for the control condition.

Outputs (book Part 1.8 layout):
  data/processed/prescriptions.csv   rx_id, pool, n_drugs
  data/processed/rx_drugs.csv        rx_id, position, raw_string, gold_generic,
                                     form_token, strength_token, dose_token,
                                     duration_token
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from src.build_catalogue import load_ddinter_names
from src.generic_names import to_ddinter_components

FORMS = ["Tab.", "Cap.", "Syp.", "Tab.", "Tab."]
STRENGTHS = ["500 mg", "20 mg", "10 mg", "250 mg", "5 mg", "40 mg", "100 mg", "50 mg"]
DOSES = ["1+0+1", "1+1+1", "0+0+1", "1+0+0", "0+1+0", "1+1+1+1"]
DURATIONS = ["7 days", "5 days", "14 days", "1 month", "3 months", "continue"]


def _drug_count(rng: np.random.Generator) -> int:
    return int(np.clip(1 + rng.poisson(4.06), 1, 10))


def make_pool_a(gold_csv: str, ddinter_names: set[str]) -> pd.DataFrame:
    g = pd.read_csv(gold_csv)
    g["gold_generic"] = g["generic"].map(
        lambda s: " + ".join(to_ddinter_components(s, ddinter_names)[0]))
    return g.rename(columns={"brand": "raw_string"})[["raw_string", "gold_generic"]]


def make_pool_b(cat_csv: str, n_brands: int, rng: np.random.Generator) -> pd.DataFrame:
    c = pd.read_csv(cat_csv, keep_default_na=False)
    c = c[c["form"].str.contains("Tablet|Capsule|Syrup|Suspension", case=False)]
    c = c[(c["unmapped"] == "") & (c["ddi_generics"] != "")]
    # only brands with one unambiguous generic set
    amb = c.groupby("brand_clean")["ddi_generics"].nunique()
    c = c[c["brand_clean"].isin(amb[amb == 1].index)]
    c = c.drop_duplicates("brand_clean")
    idx = rng.choice(len(c), size=min(n_brands, len(c)), replace=False)
    c = c.iloc[np.sort(idx)]
    return c.rename(columns={"brand": "raw_string", "ddi_generics": "gold_generic"})[
        ["raw_string", "gold_generic"]]


def simulate(pool: pd.DataFrame, n_rx: int, rng: np.random.Generator,
             prefix: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    rx_rows, drug_rows = [], []
    for i in range(n_rx):
        rx_id = f"{prefix}{i:04d}"
        k = min(_drug_count(rng), len(pool))
        picks = rng.choice(len(pool), size=k, replace=False)
        rx_rows.append({"rx_id": rx_id, "pool": prefix.rstrip("_"), "n_drugs": k})
        for pos, j in enumerate(picks, start=1):
            drug_rows.append({
                "rx_id": rx_id, "position": pos,
                "raw_string": pool.iloc[j]["raw_string"],
                "gold_generic": pool.iloc[j]["gold_generic"],
                "form_token": FORMS[rng.integers(len(FORMS))],
                "strength_token": STRENGTHS[rng.integers(len(STRENGTHS))],
                "dose_token": DOSES[rng.integers(len(DOSES))],
                "duration_token": DURATIONS[rng.integers(len(DURATIONS))],
            })
    return pd.DataFrame(rx_rows), pd.DataFrame(drug_rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-rx", type=int, default=500)
    ap.add_argument("--n-brands-b", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    names = load_ddinter_names("data/processed/ddinter_cleaned.csv")
    pa = make_pool_a("data/processed/gold_brands.csv", names)
    pb = make_pool_b("data/processed/catalogue_bd.csv", a.n_brands_b, rng)
    rxa, da = simulate(pa, a.n_rx, rng, "A_")
    rxb, db = simulate(pb, a.n_rx, rng, "B_")
    pd.concat([rxa, rxb]).to_csv("data/processed/prescriptions.csv", index=False)
    pd.concat([da, db]).to_csv("data/processed/rx_drugs.csv", index=False)
    for name, rx in (("A", rxa), ("B", rxb)):
        print(f"pool {name}: {len(rx)} rx, mean drugs {rx.n_drugs.mean():.2f}")


if __name__ == "__main__":
    main()
