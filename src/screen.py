"""Clinical safety screening detectors: DDI, polypharmacy, and antimicrobial stewardship."""

from __future__ import annotations

import itertools
import os
import sys
from typing import Any

# Ensure root workspace is in sys.path when script is run directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

try:
    from src.ddi import canonicalize_generic, get_interaction, load_ddi
except ModuleNotFoundError:
    from ddi import canonicalize_generic, get_interaction, load_ddi


# Curated antimicrobial drug -> pharmacological class map (canonical generic names).
# Note: beta-lactamase inhibitors such as clavulanic acid are intentionally excluded.
ANTIMICROBIAL_CLASSES: dict[str, str] = {
    # Penicillins
    "amoxicillin": "penicillin",
    "ampicillin": "penicillin",
    "cloxacillin": "penicillin",
    "flucloxacillin": "penicillin",
    "penicillin v": "penicillin",
    "piperacillin": "penicillin",
    # Cephalosporins
    "cefaclor": "cephalosporin",
    "cefepime": "cephalosporin",
    "cefixime": "cephalosporin",
    "cefpodoxime": "cephalosporin",
    "cefradine": "cephalosporin",
    "ceftazidime": "cephalosporin",
    "ceftriaxone": "cephalosporin",
    "cefuroxime": "cephalosporin",
    "cephalexin": "cephalosporin",
    # Macrolides
    "azithromycin": "macrolide",
    "clarithromycin": "macrolide",
    "erythromycin": "macrolide",
    "roxithromycin": "macrolide",
    # Fluoroquinolones
    "ciprofloxacin": "fluoroquinolone",
    "gatifloxacin": "fluoroquinolone",
    "levofloxacin": "fluoroquinolone",
    "moxifloxacin": "fluoroquinolone",
    "ofloxacin": "fluoroquinolone",
    # Nitroimidazoles
    "metronidazole": "nitroimidazole",
    "ornidazole": "nitroimidazole",
    "secnidazole": "nitroimidazole",
    "tinidazole": "nitroimidazole",
    # Tetracyclines
    "doxycycline": "tetracycline",
    "minocycline": "tetracycline",
    "tetracycline": "tetracycline",
    # Aminoglycosides
    "amikacin": "aminoglycoside",
    "gentamicin": "aminoglycoside",
    "neomycin": "aminoglycoside",
    "tobramycin": "aminoglycoside",
    # Sulfonamides / Trimethoprim
    "cotrimoxazole": "sulfonamide_tmp",
    "sulfamethoxazole": "sulfonamide_tmp",
    "trimethoprim": "sulfonamide_tmp",
    # Carbapenems
    "ertapenem": "carbapenem",
    "imipenem": "carbapenem",
    "meropenem": "carbapenem",
    # Glycopeptides
    "teicoplanin": "glycopeptide",
    "vancomycin": "glycopeptide",
    # Lincosamides
    "clindamycin": "lincosamide",
    "lincomycin": "lincosamide",
    # Oxazolidinones
    "linezolid": "oxazolidinone",
    # Nitrofurans
    "nitrofurantoin": "nitrofuran",
    # Azole antifungals
    "fluconazole": "azole_antifungal",
    "itraconazole": "azole_antifungal",
    "ketoconazole": "azole_antifungal",
    "voriconazole": "azole_antifungal",
    # Antivirals
    "acyclovir": "antiviral",
    "oseltamivir": "antiviral",
    "remdesivir": "antiviral",
    "valacyclovir": "antiviral",
}


def _deduplicate_generics(generics: list[Any]) -> list[str]:
    """Return deterministically sorted, canonicalized unique generic names."""
    cleaned = {
        canonicalize_generic(g)
        for g in generics
        if isinstance(g, str) and canonicalize_generic(g)
    }
    return sorted(cleaned)


def check_interactions(
    rx_id: str,
    generics: list[str],
    lookup: dict[tuple[str, str], str],
    include_unknown: bool = True,
) -> list[dict[str, Any]]:
    """Evaluate all pairwise combinations of canonical generics against the DDI lookup table."""
    alerts: list[dict[str, Any]] = []
    cleaned_generics = _deduplicate_generics(generics)

    for drug_a, drug_b in itertools.combinations(cleaned_generics, 2):
        severity = get_interaction(
            drug_a, drug_b, lookup, include_unknown=include_unknown
        )
        if severity:
            alerts.append({
                "rx_id": rx_id,
                "alert_type": "ddi",
                "drug_a": drug_a,
                "drug_b": drug_b,
                "severity": severity,
            })

    return alerts


def check_polypharmacy(
    rx_id: str, generics: list[str], threshold: int = 5
) -> list[dict[str, Any]]:
    """Flag prescriptions whose unique canonical active generic count is >= threshold."""
    if threshold < 1:
        raise ValueError(f"polypharmacy threshold must be >= 1, got {threshold}")

    unique_generics = _deduplicate_generics(generics)
    if len(unique_generics) >= threshold:
        return [{
            "rx_id": rx_id,
            "alert_type": "polypharmacy",
            "drug_a": f"count_{len(unique_generics)}",
            "drug_b": "N/A",
            "severity": "warning",
        }]
    return []


def check_antimicrobial(rx_id: str, generics: list[str]) -> list[dict[str, Any]]:
    """Detect co-prescribed (>=2) or same-class redundant antimicrobial pairs."""
    unique_generics = _deduplicate_generics(generics)
    antimicrobials = [g for g in unique_generics if g in ANTIMICROBIAL_CLASSES]
    if len(antimicrobials) < 2:
        return []

    alerts: list[dict[str, Any]] = []
    for drug_a, drug_b in itertools.combinations(antimicrobials, 2):
        same_class = ANTIMICROBIAL_CLASSES[drug_a] == ANTIMICROBIAL_CLASSES[drug_b]
        alerts.append({
            "rx_id": rx_id,
            "alert_type": "antimicrobial",
            "drug_a": drug_a,
            "drug_b": drug_b,
            "severity": "major" if same_class else "moderate",
        })
    return alerts


def screen_prescription(
    rx_id: str,
    generics: list[str],
    lookup: dict[tuple[str, str], str],
    polypharmacy_threshold: int = 5,
    include_unknown_ddi: bool = True,
) -> list[dict[str, Any]]:
    """Run all three clinical safety detectors (DDI, polypharmacy, antimicrobial) on one Rx."""
    alerts: list[dict[str, Any]] = []
    alerts.extend(
        check_interactions(
            rx_id, generics, lookup, include_unknown=include_unknown_ddi
        )
    )
    alerts.extend(
        check_polypharmacy(rx_id, generics, threshold=polypharmacy_threshold)
    )
    alerts.extend(check_antimicrobial(rx_id, generics))
    return alerts


if __name__ == "__main__":
    print("Testing screen.py...")
    ddi_path = "data/processed/ddinter_cleaned.csv"
    lookup = load_ddi(ddi_path)

    sample_rx = ["naltrexone", "abacavir", "paracetamol", "ciprofloxacin", "azithromycin"]
    results = screen_prescription("RX_TEST_001", sample_rx, lookup)

    print(f"Generated {len(results)} alert(s):")
    for alert in results:
        print(
            f"  [{alert['alert_type'].upper()}] {alert['drug_a']} <-> {alert['drug_b']} | Severity: {alert['severity']}"
        )