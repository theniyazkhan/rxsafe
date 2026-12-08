import os
import pandas as pd
import pytest

from src.catalogue import (
    clean_name,
    expand_catalogue,
    get_catalogue_stats,
    load_catalogue,
    load_config,
    resolve_catalogue_path,
    split_combo,
)


def test_combo_splits_on_plus():
    assert split_combo("Paracetamol + Caffeine") == ["paracetamol", "caffeine"]


def test_combo_splits_on_ampersand():
    assert split_combo("Magnesium Hydroxide & Aluminium Hydroxide") == [
        "magnesium hydroxide",
        "aluminium hydroxide",
    ]


def test_single_drug_stays_single():
    assert split_combo("Metronidazole") == ["metronidazole"]


def test_spaces_preserved():
    assert clean_name("Napa Extra") == "napa extra"


def test_clean_name_handles_non_strings_and_punctuation():
    assert clean_name(None) == ""
    assert clean_name(float("nan")) == ""
    assert clean_name("  Neuro-B (500mg)  ") == "neuro b 500mg"


def test_split_combo_all_separators_and_dedup():
    assert split_combo("Drug A / Drug B, Drug C and Drug A") == [
        "drug a",
        "drug b",
        "drug c",
    ]
    assert split_combo(None) == []


def test_load_catalogue_supports_both_schemas_and_sorts(tmp_path):
    csv_a = tmp_path / "cat_a.csv"
    pd.DataFrame(
        [
            {"brand name": "Seclo", "generic": "Omeprazole"},
            {"brand name": "Napa", "generic": "Paracetamol"},
            {"brand name": "Napa", "generic": "Paracetamol"},
            {"brand name": "", "generic": "Ibuprofen"},
        ]
    ).to_csv(csv_a, index=False)

    df_a = load_catalogue(str(csv_a))
    assert list(df_a["brand_clean"]) == ["napa", "seclo"]
    assert list(df_a["generic_clean"]) == ["paracetamol", "omeprazole"]

    csv_b = tmp_path / "cat_b.csv"
    pd.DataFrame(
        [
            {"brand": "Ace", "generic": "paracetamol"},
            {"brand": "Amodis", "generic": "metronidazole"},
        ]
    ).to_csv(csv_b, index=False)

    df_b = load_catalogue(str(csv_b))
    assert list(df_b["brand_clean"]) == ["ace", "amodis"]


def test_load_catalogue_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_catalogue(str(tmp_path / "missing.csv"))

    bad_csv = tmp_path / "bad.csv"
    pd.DataFrame([{"foo": "bar"}]).to_csv(bad_csv, index=False)
    with pytest.raises(ValueError):
        load_catalogue(str(bad_csv))


def test_expand_catalogue_empty_and_dedup():
    empty_exp = expand_catalogue(pd.DataFrame(columns=["brand_clean", "generic"]))
    assert empty_exp.empty
    assert list(empty_exp.columns) == [
        "brand_clean",
        "generic_clean",
        "combo_id",
        "combo_size",
    ]

    df = pd.DataFrame(
        [
            {"brand_clean": "napa", "generic": "Paracetamol"},
            {"brand_clean": "napa", "generic": "Paracetamol"},
            {"brand_clean": "napa extra", "generic": "Paracetamol + Caffeine"},
        ]
    )
    exp = expand_catalogue(df)
    assert len(exp) == 3
    stats = get_catalogue_stats(exp)
    assert stats == {
        "total_rows": 3,
        "unique_brands": 2,
        "unique_generics": 2,
        "combo_brands": 1,
    }


def test_config_and_path_resolution(tmp_path):
    cfg = load_config("config.yaml")
    assert cfg["paths"]["catalogue"] == "data/processed/gold_brands.csv"
    assert cfg["paths"]["ddinter"] == "data/processed/ddinter_cleaned.csv"
    assert resolve_catalogue_path(cfg) == "data/processed/gold_brands.csv"
    if os.path.exists("data/raw/medicine_sample_7rows.csv"):  # raw/ is gitignored
        assert resolve_catalogue_path(cfg, use_sample=True) == "data/raw/medicine_sample_7rows.csv"

    ext_file = tmp_path / "medicine.csv"
    ext_file.write_text("brand name,generic\nNapa,Paracetamol\n", encoding="utf-8")
    custom_cfg = {
        "paths": {
            "catalogue": "data/processed/gold_brands.csv",
            "catalogue_external": str(ext_file),
            "catalogue_sample": "data/raw/medicine_sample_7rows.csv",
        }
    }
    assert resolve_catalogue_path(custom_cfg, prefer_external=True) == str(ext_file)


def test_gold_brands_catalogue_exact_stats():
    raw_df = load_catalogue("data/processed/gold_brands.csv")
    exp_df = expand_catalogue(raw_df)
    stats = get_catalogue_stats(exp_df)
    assert stats["unique_brands"] == 128
    assert stats["unique_generics"] == 68
    assert stats["combo_brands"] == 10
