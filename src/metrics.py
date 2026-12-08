"""Safety-screen evaluation metrics, scoped per prescription.

An alert's identity is (rx_id, alert_type, drug_a, drug_b) with the drug pair
sorted, so the same pair in two different prescriptions counts twice.

Severity-weighted recall (SWR) weights each reference DDI alert by its DDInter
severity: major 3, moderate 2, minor 1, unknown 1 (unknown weight is a
documented choice; DDInter marks ~18.6% of pairs Unknown).
"""

from __future__ import annotations

from typing import Iterable

import numpy as np

SEVERITY_WEIGHTS = {
    "major": 3.0,
    "moderate": 2.0,
    "minor": 1.0,
    "unknown": 1.0,
}


def _canonical_pair(drug_a: str, drug_b: str) -> tuple[str, str]:
    a, b = str(drug_a).strip().lower(), str(drug_b).strip().lower()
    return (min(a, b), max(a, b))


def alert_key(alert: dict) -> tuple:
    a, b = _canonical_pair(alert.get("drug_a", ""), alert.get("drug_b", ""))
    if alert.get("alert_type") == "polypharmacy":
        a, b = "", ""  # the count string is not part of identity
    return (str(alert.get("rx_id", "")), alert.get("alert_type", "ddi"), a, b)


def _weights(alerts: Iterable[dict], alert_type: str) -> dict[tuple, float]:
    out: dict[tuple, float] = {}
    for al in alerts:
        if al.get("alert_type") != alert_type:
            continue
        sev = str(al.get("severity", "minor")).strip().lower()
        out[alert_key(al)] = SEVERITY_WEIGHTS.get(sev, 1.0)
    return out


def score_alerts(reference: list[dict], predicted: list[dict],
                 alert_type: str = "ddi") -> dict:
    """Precision, recall, F1 and severity-weighted recall for one alert type."""
    ref = _weights(reference, alert_type)
    pred = _weights(predicted, alert_type)
    tp = set(ref) & set(pred)
    precision = len(tp) / len(pred) if pred else (1.0 if not ref else 0.0)
    recall = len(tp) / len(ref) if ref else 1.0
    f1 = (2 * precision * recall / (precision + recall)
          if precision + recall > 0 else 0.0)
    tot = sum(ref.values())
    swr = sum(ref[k] for k in tp) / tot if tot else 1.0
    major = {k for k, w in ref.items() if w == SEVERITY_WEIGHTS["major"]}
    major_recall = len(major & tp) / len(major) if major else float("nan")
    return {
        "n_ref": len(ref), "n_pred": len(pred), "tp": len(tp),
        "fp": len(set(pred) - set(ref)), "fn": len(set(ref) - set(pred)),
        "precision": precision, "recall": recall, "f1": f1,
        "swr": swr, "major_recall": major_recall,
    }


def calculate_metrics(
    ground_truth_alerts: list[dict],
    predicted_alerts: list[dict],
    total_prescriptions: int = 1,
    abstained_prescriptions: int = 0,
) -> dict:
    """Backward-compatible DDI summary (now rx-scoped)."""
    s = score_alerts(ground_truth_alerts, predicted_alerts, "ddi")
    return {
        "ground_truth_count": s["n_ref"],
        "predicted_count": s["n_pred"],
        "true_positives": s["tp"],
        "precision": round(s["precision"], 4),
        "recall": round(s["recall"], 4),
        "severity_weighted_recall": round(s["swr"], 4),
        "abstention_rate": round(
            abstained_prescriptions / total_prescriptions
            if total_prescriptions > 0 else 0.0, 4),
    }


def bootstrap_ci(reference: list[dict], predicted: list[dict], rx_ids: list[str],
                 metric: str = "swr", alert_type: str = "ddi", n_boot: int = 1000,
                 seed: int = 42, alpha: float = 0.05) -> tuple[float, float, float]:
    """Prescription-level bootstrap CI: resample rx_ids with replacement.

    Duplicated rx_ids are given distinct suffixes so a prescription drawn twice
    contributes twice.
    """
    rng = np.random.default_rng(seed)
    by_rx_ref: dict[str, list[dict]] = {}
    by_rx_pred: dict[str, list[dict]] = {}
    for a in reference:
        by_rx_ref.setdefault(str(a["rx_id"]), []).append(a)
    for a in predicted:
        by_rx_pred.setdefault(str(a["rx_id"]), []).append(a)
    ids = [str(r) for r in rx_ids]
    point = score_alerts(reference, predicted, alert_type)[metric]
    stats = []
    for _ in range(n_boot):
        sample = rng.choice(len(ids), size=len(ids), replace=True)
        ref_s, pred_s = [], []
        for j, idx in enumerate(sample):
            rid = ids[idx]
            for a in by_rx_ref.get(rid, []):
                ref_s.append({**a, "rx_id": f"{rid}#{j}"})
            for a in by_rx_pred.get(rid, []):
                pred_s.append({**a, "rx_id": f"{rid}#{j}"})
        stats.append(score_alerts(ref_s, pred_s, alert_type)[metric])
    lo, hi = np.nanpercentile(stats, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(point), float(lo), float(hi)


if __name__ == "__main__":
    gt = [
        {"rx_id": "1", "alert_type": "ddi", "drug_a": "ciprofloxacin",
         "drug_b": "theophylline", "severity": "Major"},
        {"rx_id": "1", "alert_type": "ddi", "drug_a": "aspirin",
         "drug_b": "paracetamol", "severity": "Minor"},
    ]
    preds = [{"rx_id": "1", "alert_type": "ddi", "drug_a": "paracetamol",
              "drug_b": "aspirin", "severity": "Minor"}]
    print(score_alerts(gt, preds))
