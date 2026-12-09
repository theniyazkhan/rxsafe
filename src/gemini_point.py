"""Safety-screen metrics at Gemini's measured CER with its measured error model.

    python -m src.gemini_point
Writes results/tables/gemini_operating_point.csv (+ _runs.csv).
"""
import json

import pandas as pd
import yaml

from src import propagation as P


def main() -> None:
    cfg = yaml.safe_load(open("config.yaml"))
    m = "results/recognition/confusion_gemini.json"
    cer = round(json.load(open(m))["corpus_cer"], 4)
    d = pd.concat([P.propagation(P.Context(cfg, pool), [cer], 10, [m], 42) for pool in "AB"])
    d.to_csv("results/tables/gemini_operating_point_runs.csv", index=False)
    cols = ["ddi_swr", "ddi_recall", "ddi_precision", "ddi_major_recall", "amr_presence_recall",
            "name_correct", "name_abstain", "name_substituted", "realised_name_cer"]
    s = d.groupby("pool")[cols].agg(["mean", "std"]).round(3)
    s.to_csv("results/tables/gemini_operating_point.csv")
    print(s.T)


if __name__ == "__main__":
    main()
