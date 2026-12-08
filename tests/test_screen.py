import pandas as pd
import pytest

from src.ddi import _make_pair, canonicalize_generic, get_interaction, load_ddi
from src.screen import (
    check_antimicrobial,
    check_interactions,
    check_polypharmacy,
    screen_prescription,
)


def _write_mini_ddi(tmp_path):
    csv_path = tmp_path / "mini_ddi.csv"
    pd.DataFrame(
        [
            {"Drug_A": "Ciprofloxacin", "Drug_B": "Glyburide", "Level": "Major"},
            {
                "Drug_A": "Aluminum hydroxide",
                "Drug_B": "Ciprofloxacin",
                "Level": "Moderate",
            },
            {"Drug_A": "Acetaminophen", "Drug_B": "Warfarin", "Level": "Moderate"},
            {"Drug_A": "Cetirizine", "Drug_B": "Metformin", "Level": "Unknown"},
        ]
    ).to_csv(csv_path, index=False)
    return str(csv_path)


def test_canonicalize_generic_and_make_pair():
    assert canonicalize_generic("  Paracetamol  ") == "acetaminophen"
    assert canonicalize_generic("Aluminium Hydroxide") == "aluminum hydroxide"
    assert canonicalize_generic("Glibenclamide") == "glyburide"
    assert canonicalize_generic("Cephradine") == "cefradine"
    assert canonicalize_generic("Vitamin D3") == "cholecalciferol"
    assert canonicalize_generic(None) == ""
    assert _make_pair("Paracetamol", "Warfarin") == ("acetaminophen", "warfarin")


def test_load_ddi_include_unknown_and_errors(tmp_path):
    ddi_path = _write_mini_ddi(tmp_path)

    full = load_ddi(ddi_path, include_unknown=True)
    assert len(full) == 4
    assert full[("cetirizine", "metformin")] == "unknown"

    filtered = load_ddi(ddi_path, include_unknown=False)
    assert len(filtered) == 3
    assert ("cetirizine", "metformin") not in filtered

    with pytest.raises(FileNotFoundError):
        load_ddi(str(tmp_path / "missing.csv"))

    bad_csv = tmp_path / "bad_ddi.csv"
    pd.DataFrame([{"a": 1}]).to_csv(bad_csv, index=False)
    with pytest.raises(ValueError):
        load_ddi(str(bad_csv))


def test_get_interaction_synonyms_bidirectional_and_self_guard(tmp_path):
    lookup = load_ddi(_write_mini_ddi(tmp_path), include_unknown=True)

    assert get_interaction("glibenclamide", "ciprofloxacin", lookup) == "major"
    assert get_interaction("ciprofloxacin", "glibenclamide", lookup) == "major"
    assert get_interaction("aluminium hydroxide", "ciprofloxacin", lookup) == "moderate"
    assert get_interaction("paracetamol", "warfarin", lookup) == "moderate"
    assert get_interaction("cetirizine", "metformin", lookup, include_unknown=False) is None

    # Synonym-equivalent drugs must never trigger self-interaction
    assert get_interaction("paracetamol", "acetaminophen", lookup) is None
    assert get_interaction("vitamin d3", "cholecalciferol", lookup) is None


def test_check_interactions_deterministic_and_deduplicated(tmp_path):
    lookup = load_ddi(_write_mini_ddi(tmp_path))

    alerts_a = check_interactions(
        "RX_01", ["ciprofloxacin", "glibenclamide", "paracetamol", "acetaminophen"], lookup
    )
    alerts_b = check_interactions(
        "RX_01", ["acetaminophen", "glibenclamide", "ciprofloxacin"], lookup
    )

    assert alerts_a == alerts_b
    assert alerts_a == [
        {
            "rx_id": "RX_01",
            "alert_type": "ddi",
            "drug_a": "ciprofloxacin",
            "drug_b": "glyburide",
            "severity": "major",
        }
    ]


def test_check_polypharmacy_threshold_and_synonym_dedup():
    # 4 unique generics -> no alert at threshold=5
    assert (
        check_polypharmacy(
            "RX_02",
            ["paracetamol", "acetaminophen", "omeprazole", "metformin", "cetirizine"],
            threshold=5,
        )
        == []
    )

    # 5 unique generics -> 1 polypharmacy warning
    alerts = check_polypharmacy(
        "RX_02",
        ["paracetamol", "omeprazole", "metformin", "cetirizine", "losartan"],
        threshold=5,
    )
    assert alerts == [
        {
            "rx_id": "RX_02",
            "alert_type": "polypharmacy",
            "drug_a": "count_5",
            "drug_b": "N/A",
            "severity": "warning",
        }
    ]

    with pytest.raises(ValueError):
        check_polypharmacy("RX_02", ["paracetamol"], threshold=0)


def test_check_antimicrobial_classes_and_clavulanic_acid_exclusion():
    # Single antimicrobial or beta-lactam + clavulanic acid -> no alert
    assert check_antimicrobial("RX_03", ["paracetamol", "ciprofloxacin"]) == []
    assert check_antimicrobial("RX_03", ["amoxicillin", "clavulanic acid"]) == []

    # Cross-class co-prescription -> moderate
    cross = check_antimicrobial("RX_03", ["azithromycin", "ciprofloxacin", "paracetamol"])
    assert cross == [
        {
            "rx_id": "RX_03",
            "alert_type": "antimicrobial",
            "drug_a": "azithromycin",
            "drug_b": "ciprofloxacin",
            "severity": "moderate",
        }
    ]

    # Same-class redundant cephalosporins (with cephradine -> cefradine synonym) -> major
    same_cls = check_antimicrobial("RX_03", ["cefixime", "cephradine"])
    assert same_cls == [
        {
            "rx_id": "RX_03",
            "alert_type": "antimicrobial",
            "drug_a": "cefixime",
            "drug_b": "cefradine",
            "severity": "major",
        }
    ]


def test_screen_prescription_combines_all_detectors(tmp_path):
    lookup = load_ddi(_write_mini_ddi(tmp_path))
    generics = ["ciprofloxacin", "glibenclamide", "azithromycin", "paracetamol", "omeprazole"]
    alerts = screen_prescription("RX_04", generics, lookup, polypharmacy_threshold=5)

    alert_types = [a["alert_type"] for a in alerts]
    assert "ddi" in alert_types
    assert "polypharmacy" in alert_types
    assert "antimicrobial" in alert_types


def test_real_ddinter_synonym_coverage():
    lookup = load_ddi("data/processed/ddinter_cleaned.csv", include_unknown=True)
    assert len(lookup) == 160235
    assert get_interaction("glibenclamide", "ciprofloxacin", lookup) == "major"
    assert get_interaction("aluminium hydroxide", "ciprofloxacin", lookup) == "moderate"
    assert get_interaction("paracetamol", "warfarin", lookup) == "moderate"
