import numpy as np
import yaml

from src.inject import ConfusionModel, cer, corpus_cer, corrupt, get_model
from src.metrics import bootstrap_ci, score_alerts


def test_corrupt_zero_rate_is_identity():
    rng = np.random.default_rng(0)
    assert corrupt("Napa Extra", 0.0, rng) == "Napa Extra"


def test_corrupt_is_seeded_and_hits_target_rate():
    names = ["azithrocin", "esomeprazole", "montelukast"] * 400
    out1 = [corrupt(n, 0.10, np.random.default_rng([1, i])) for i, n in enumerate(names)]
    out2 = [corrupt(n, 0.10, np.random.default_rng([1, i])) for i, n in enumerate(names)]
    assert out1 == out2
    assert 0.08 < corpus_cer(list(zip(names, out1))) < 0.12


def test_confusion_from_pairs_learns_substitution():
    m = ConfusionModel.from_pairs([("napa", "nopa")] * 50)
    assert max(m.sub_table["a"], key=m.sub_table["a"].get) == "o"
    assert m.op_weights["sub"] == 1.0


def test_cer():
    assert cer("napa", "napa") == 0.0
    assert cer("napa", "nopa") == 0.25
    assert get_model("uniform").name == "uniform"


def test_metrics_are_rx_scoped_and_severity_weighted():
    ref = [{"rx_id": "1", "alert_type": "ddi", "drug_a": "a", "drug_b": "b", "severity": "major"},
           {"rx_id": "2", "alert_type": "ddi", "drug_a": "a", "drug_b": "b", "severity": "minor"}]
    pred = [{"rx_id": "1", "alert_type": "ddi", "drug_a": "b", "drug_b": "a", "severity": "major"}]
    s = score_alerts(ref, pred)
    assert s["recall"] == 0.5 and s["precision"] == 1.0
    assert s["swr"] == 0.75  # 3 / (3 + 1)
    p, lo, hi = bootstrap_ci(ref, pred, ["1", "2"], n_boot=200)
    assert lo <= p <= hi


def test_clean_names_through_gold_n_give_perfect_screen():
    from src.propagation import Context, clean_names, run_pass, summarise
    cfg = yaml.safe_load(open("config.yaml"))
    ctx = Context(cfg, "B")
    pred, log = run_pass(ctx, clean_names(ctx), ctx.gold_n)
    s = summarise(ctx, pred, log)
    assert s["ddi_swr"] == 1.0 and s["ddi_precision"] == 1.0


def test_safe_normalizer_flags_short_and_keeps_exact():
    from src.normalize import SafeNormalizer
    n = SafeNormalizer("data/processed/catalogue_bd.csv", 0.85, 0.86, 0.04, 5, True)
    assert n.normalize("Napa")["abstained"] is False          # exact match kept
    assert n.normalize("Napx")["flag"] in ("short", "no_match")  # short misread flagged
    r = n.normalize("Esopirin")                                  # Ecosprin misread
    assert r["abstained"] or r["matched_generic"]
