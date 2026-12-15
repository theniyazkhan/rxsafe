import os

import pandas as pd
import pytest

from src.normalize_v2 import NormaliserV2, clean_reading

CAT = "data/processed/catalogue_bd.csv"
DDI = "data/processed/ddinter_cleaned.csv"
pytestmark = pytest.mark.skipif(not (os.path.exists(CAT) and os.path.exists(DDI)),
                                reason="processed data not present")


@pytest.fixture(scope="module")
def norm():
    d = pd.read_csv(DDI)
    return NormaliserV2(CAT, set(d.Drug_A_clean) | set(d.Drug_B_clean))


def test_clean_reading_drops_strength_and_form():
    assert clean_reading("Tab. Fexo 120 mg?") == "fexo"


def test_generic_name_is_accepted(norm):
    assert norm.normalize("Ceftriaxone")["matched_generic"] == ["ceftriaxone"]


def test_abbreviation(norm):
    assert norm.normalize("KCL")["matched_generic"] == ["potassium chloride"]


def test_short_first_word_is_not_trusted(norm):
    assert norm.normalize("m-lcon")["matched_generic"] is None


def test_unknown_short_brand_is_flagged_not_guessed(norm):
    assert norm.normalize("Empa")["matched_generic"] is None


def test_slash_parts_naming_different_drugs_are_flagged(norm):
    r = norm.normalize("KT/KCL")
    assert r["abstained"] and r["flag"] == "slash_conflict"
