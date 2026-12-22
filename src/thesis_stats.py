"""Statistics added in thesis v10.4 (all from existing results; no new runs of the readers).

1. Least-squares slope of SWR against achieved CER (12 error levels), per pool and error model.
2. Exact McNemar test of wrong-drug matches, plain (0.85) against the safety-aware normaliser,
   on the 136 held-out readings and on all 600.
3. Gemini's reading accuracy on all verified page names, including names no normaliser maps.
4. Real-page screening against two references: verified names mapped with v2 (main) and with
   the plain page normaliser (sensitivity).

    python -m src.thesis_stats
Writes results/tables/thesis_stats.json.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import yaml
from scipy import stats

from src.ddi import load_ddi
from src.metrics import score_alerts
from src.normalize import CatalogueNormalizer, SafeNormalizer
from src.normalize_v2 import NormaliserV2, clean_reading
from src.norm_v2_eval import CAT, outcome, v1_page
from src.page_readings import _cer
from src.screen import screen_prescription


def slopes() -> dict:
    p = pd.read_csv("results/tables/propagation_summary.csv")
    out = {}
    for (pool, model), g in p.groupby(["pool", "model"]):
        x, y = g.realised_name_cer.values * 100, g.ddi_swr.values * 100
        r = stats.linregress(x, y)
        t = stats.t.ppf(0.975, len(x) - 2)
        quad = np.polyfit(x, y, 2)
        rss_lin = float(((y - (r.intercept + r.slope * x)) ** 2).sum())
        rss_quad = float(((y - np.polyval(quad, x)) ** 2).sum())
        key = f"{pool}_{'gemini' if model.endswith('.json') else model}"
        out[key] = {"levels": int(len(x)), "slope": round(r.slope, 3), "se": round(r.stderr, 3),
                    "ci95": [round(r.slope - t * r.stderr, 3), round(r.slope + t * r.stderr, 3)],
                    "r2": round(r.rvalue ** 2, 4), "rss_linear": round(rss_lin, 2),
                    "rss_quadratic": round(rss_quad, 2)}
    return out


def mcnemar() -> dict:
    d = pd.read_csv("results/recognition/gemini_rxhandbd.csv", keep_default_na=False)
    plain, safe = CatalogueNormalizer(CAT, 0.85), SafeNormalizer(CAT, 0.85, 0.86, 0.04, 5, True)
    gold = {g: set(plain.normalize(g)["matched_generic"] or []) for g in d.gold.unique()}
    op = np.array([outcome(plain.normalize(r), gold[g]) for g, r in zip(d.gold, d.vlm_text)])
    os_ = np.array([outcome(safe.normalize(r), gold[g]) for g, r in zip(d.gold, d.vlm_text)])
    out = {}
    for name, sl in (("heldout_136", slice(464, None)), ("all_600", slice(None))):
        pw, sw = op[sl] == "wrong", os_[sl] == "wrong"
        b, c = int((pw & ~sw).sum()), int((~pw & sw).sum())
        out[name] = {"n": int(len(op[sl])), "wrong_plain_only": b, "wrong_safe_only": c,
                     "wrong_both": int((pw & sw).sum()),
                     "exact_mcnemar_p": float(stats.binomtest(b, b + c, 0.5).pvalue) if b + c else None}
    return out


def pages() -> dict:
    cfg = yaml.safe_load(open("config.yaml"))
    lk = load_ddi(cfg["paths"]["ddinter"], include_unknown=False)
    ddi = pd.read_csv(cfg["paths"]["ddinter"])
    v2 = NormaliserV2(CAT, set(ddi.Drug_A_clean) | set(ddi.Drug_B_clean))
    ref = pd.read_csv("results/tables/pages_verified_reference.csv", keep_default_na=False)
    for col in ("g_v1", "g_v2"):
        ref[col] = ref[col].map(lambda s: s.split(" + ") if s else None)
    g = pd.read_csv("results/recognition/gemini_pages.csv", keep_default_na=False)
    full = ref.merge(g[["rx_id", "position", "vlm_text"]], on=["rx_id", "position"], how="inner")
    exact = full.vlm_text.map(clean_reading) == full.reference.map(clean_reading)
    cer = np.array([_cer(clean_reading(a), clean_reading(b)) for a, b in zip(full.vlm_text, full.reference)])
    mp = full.g_v2.notna().values
    out = {"read_by_gemini": {"names": int(len(full)), "pages": int(full.rx_id.nunique()),
                              "exact": round(float(exact.mean()), 4), "cer": round(float(np.nanmean(cer)), 4)},
           "unmappable": {"names": int((~mp).sum()), "exact": round(float(exact[~mp].mean()), 4),
                          "cer": round(float(np.nanmean(cer[~mp])), 4)}}
    pages39 = sorted(full[mp].rx_id.unique())
    sub = full[full.rx_id.isin(pages39)]
    out["screening_pages"] = {"pages": len(pages39), "verified_names": int(ref.rx_id.isin(pages39).sum()),
                              "read_by_gemini": int(len(sub)), "mappable_v2": int(sub.g_v2.notna().sum())}
    for refcol in ("g_v2", "g_v1"):
        R, P1, P2 = [], [], []
        for rid, grp in sub.groupby("rx_id"):
            R += screen_prescription(rid, sum((x or [] for x in grp[refcol]), []), lk, include_unknown_ddi=False)
            P1 += screen_prescription(rid, sum((v1_page(t) or [] for t in grp.vlm_text), []), lk,
                                      include_unknown_ddi=False)
            P2 += screen_prescription(rid, sum((v2.normalize(t)["matched_generic"] or [] for t in grp.vlm_text), []),
                                      lk, include_unknown_ddi=False)
        sc = lambda pred: {k: round(float(v), 4) for k, v in score_alerts(R, pred, "ddi").items()  # noqa: E731
                           if k in ("tp", "fp", "fn", "precision", "recall", "swr", "major_recall")}
        out[f"reference_{refcol}"] = {
            "alerts": sum(1 for x in R if x["alert_type"] == "ddi"),
            "major": sum(1 for x in R if x["alert_type"] == "ddi" and str(x.get("severity", "")).lower() == "major"),
            "gemini_plain": sc(P1), "gemini_v2": sc(P2)}
    return out


def main() -> None:
    res = {"slopes": slopes(), "mcnemar": mcnemar(), "pages": pages()}
    with open("results/tables/thesis_stats.json", "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
