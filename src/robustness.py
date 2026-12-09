"""Robustness checks for the headline numbers.

1. Prescription-level bootstrap 95% intervals (1,000 resamples of prescriptions)
   for SWR at CER 0, 5%, 10% and at Gemini's measured CER, pools A and B.
2. Sensitivity to DDInter "Unknown" pairs: the same sweep with Unknown pairs
   counted as alerts (weight 1).

    python -m src.robustness
Writes results/tables/bootstrap_ci.csv and results/tables/unknown_sensitivity.csv.
"""

from __future__ import annotations

import copy
import json

import numpy as np
import pandas as pd
import yaml

from src import propagation as P
from src.inject import get_model
from src.metrics import bootstrap_ci


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    g_cer = round(json.load(open("results/recognition/confusion_gemini.json"))["corpus_cer"], 4)
    rows = []
    for pool in "AB":
        ctx = P.Context(cfg, pool)
        for c, model in [(0.0, "visual"), (0.05, "visual"), (0.10, "visual"),
                         (g_cer, "results/recognition/confusion_gemini.json")]:
            rng = np.random.default_rng([42, 0, int(round(c * 1000))])
            names = P.corrupt_names(ctx, c, rng, get_model(model))
            pred, _ = P.run_pass(ctx, names, ctx.live_n)
            for metric in ("swr", "recall", "precision", "major_recall"):
                pt, lo, hi = bootstrap_ci(ctx.reference, pred, ctx.rx_ids, metric=metric,
                                          n_boot=1000, seed=42)
                rows.append({"pool": pool, "target_cer": c,
                             "model": "gemini" if model.endswith(".json") else model,
                             "metric": metric, "value": pt, "ci_lo": lo, "ci_hi": hi})
    b = pd.DataFrame(rows)
    b.to_csv("results/tables/bootstrap_ci.csv", index=False)
    print(b[b.metric == "swr"].round(3).to_string())

    cfg_u = copy.deepcopy(cfg)
    cfg_u["screen"]["include_unknown"] = True
    out = []
    for pool in "AB":
        for inc, cf in ((False, cfg), (True, cfg_u)):
            ctx = P.Context(cf, pool)
            df = P.propagation(ctx, [0.0, 0.05, 0.10, g_cer], 5, ["visual"], 42)
            g = df.groupby("target_cer")[["ddi_swr", "ddi_recall", "ddi_precision", "ddi_n_ref"]].mean()
            for c, r in g.iterrows():
                out.append({"pool": pool, "include_unknown": inc, "target_cer": c, **r.to_dict()})
    u = pd.DataFrame(out)
    u.to_csv("results/tables/unknown_sensitivity.csv", index=False)
    print(u.round(3).to_string())


if __name__ == "__main__":
    main()
