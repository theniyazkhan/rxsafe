import pandas as pd
import pytest

from src.catalogue import expand_catalogue, load_catalogue, load_config, resolve_catalogue_path
from src.normalize import (
    BrandNormalizer,
    build_brand_lookup,
    build_index,
    normalize_one,
)


def _sample_expanded_with_duplicates() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"brand_clean": "seclo", "generic_clean": "omeprazole", "combo_id": 2, "combo_size": 1},
            {"brand_clean": "napa", "generic_clean": "paracetamol", "combo_id": 0, "combo_size": 1},
            {"brand_clean": "napa", "generic_clean": "paracetamol", "combo_id": 1, "combo_size": 1},
            {"brand_clean": "entacyd", "generic_clean": "magnesium hydroxide", "combo_id": 3, "combo_size": 2},
            {"brand_clean": "entacyd", "generic_clean": "aluminium hydroxide", "combo_id": 3, "combo_size": 2},
        ]
    )


def test_build_index_and_lookup_are_sorted_and_deduplicated():
    cat = _sample_expanded_with_duplicates()
    assert build_index(cat) == ["entacyd", "napa", "seclo"]

    lookup = build_brand_lookup(cat)
    assert lookup == {
        "entacyd": ["aluminium hydroxide", "magnesium hydroxide"],
        "napa": ["paracetamol"],
        "seclo": ["omeprazole"],
    }


def test_normalize_one_deduplicates_generics_for_dataframe_and_dict():
    cat = _sample_expanded_with_duplicates()
    brand_list = build_index(cat)
    lookup = build_brand_lookup(cat)

    res_df = normalize_one("Napa", brand_list, cat, threshold=0.85)
    res_dict = normalize_one("Napa", brand_list, lookup, threshold=0.85)

    assert res_df == res_dict
    assert res_df["matched_brand"] == "napa"
    assert res_df["best_candidate"] == "napa"
    assert res_df["matched_generic"] == ["paracetamol"]
    assert res_df["score"] == 1.0
    assert res_df["abstained"] is False


def test_normalize_is_deterministic_across_row_permutations():
    cat_a = pd.DataFrame(
        [
            {"brand_clean": "amoxil", "generic_clean": "amoxicillin"},
            {"brand_clean": "amodis", "generic_clean": "metronidazole"},
        ]
    )
    cat_b = cat_a.iloc[::-1].reset_index(drop=True)

    norm_a = BrandNormalizer(cat_a, threshold=0.70)
    norm_b = BrandNormalizer(cat_b, threshold=0.70)

    # "amoxis" is equidistant (5/6 chars matching) from "amodis" and "amoxil"
    out_a = norm_a.normalize("amoxis")
    out_b = norm_b.normalize("amoxis")

    assert out_a == out_b
    assert out_a["matched_brand"] == "amodis"
    assert out_a["abstained"] is False


def test_normalize_abstention_empty_and_invalid_threshold():
    cat = _sample_expanded_with_duplicates()
    normalizer = BrandNormalizer(cat, threshold=0.85)

    abstain_res = normalizer.normalize("completelyunknownbrand")
    assert abstain_res["abstained"] is True
    assert abstain_res["matched_brand"] is None
    assert abstain_res["matched_generic"] is None
    assert abstain_res["best_candidate"] in {"entacyd", "napa", "seclo"}
    assert abstain_res["score"] < 0.85

    for empty_val in ("", "   ", None, float("nan")):
        empty_res = normalizer.normalize(empty_val)
        assert empty_res == {
            "query_clean": "",
            "matched_brand": None,
            "best_candidate": None,
            "matched_generic": None,
            "score": 0.0,
            "abstained": True,
        }

    with pytest.raises(ValueError):
        normalize_one("napa", ["napa"], cat, threshold=1.2)
    with pytest.raises(ValueError):
        BrandNormalizer(cat, threshold=-0.1)


def test_normalize_batch_and_fuzzy_match():
    cat = _sample_expanded_with_duplicates()
    normalizer = BrandNormalizer(cat, threshold=0.80)

    batch = normalizer.normalize_batch(["Seclo", "Entacyd", "Secloo"])
    assert [r["matched_brand"] for r in batch] == ["seclo", "entacyd", "seclo"]
    assert batch[1]["matched_generic"] == ["aluminium hydroxide", "magnesium hydroxide"]
    assert batch[2]["abstained"] is False
    assert batch[2]["score"] > 0.80


def test_gold_brands_self_normalization_100_percent():
    cfg = load_config("config.yaml")
    cat_path = resolve_catalogue_path(cfg)
    raw_df = load_catalogue(cat_path)
    exp_df = expand_catalogue(raw_df)
    normalizer = BrandNormalizer(exp_df, threshold=cfg["normalize"]["threshold"])

    for _, row in raw_df.iterrows():
        res = normalizer.normalize(row["brand"])
        expected_generics = sorted(
            exp_df.loc[exp_df["brand_clean"] == row["brand_clean"], "generic_clean"].tolist()
        )
        assert res["abstained"] is False
        assert res["score"] == 1.0
        assert res["matched_brand"] == row["brand_clean"]
        assert res["matched_generic"] == expected_generics
