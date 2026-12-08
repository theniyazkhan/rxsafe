"""Catalogue loading, cleaning, and combination-product expansion utilities."""

from __future__ import annotations

import os
from typing import Any

import pandas as pd
import yaml

SEPARATORS = ["+", "&", " and ", "/", ","]

_BRAND_COLUMNS = ("brand name", "brand", "brand_name")
_GENERIC_COLUMNS = ("generic", "generic name", "generic_name")
_EXPANDED_COLUMNS = ["brand_clean", "generic_clean", "combo_id", "combo_size"]


def clean_name(s: Any) -> str:
    """Normalize a brand or generic string by lowercasing and stripping punctuation."""
    if not isinstance(s, str):
        return ""
    s = s.lower().strip()
    for ch in ".,()[]/-+&":
        s = s.replace(ch, " ")
    return " ".join(s.split())


def _resolve_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    """Find the first matching column name (exact first, then case-insensitive)."""
    for candidate in candidates:
        if candidate in columns:
            return candidate
    lowered = {col.lower().strip(): col for col in columns}
    for candidate in candidates:
        if candidate in lowered:
            return lowered[candidate]
    return None


def load_config(config_path: str = "config.yaml") -> dict[str, Any]:
    """Load YAML project configuration from disk."""
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file not found: '{config_path}'")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if not isinstance(config, dict):
        raise ValueError(f"Invalid configuration format in '{config_path}'")
    return config


def resolve_catalogue_path(
    config: dict[str, Any],
    use_sample: bool = False,
    prefer_external: bool = False,
) -> str:
    """Resolve the best available catalogue path from configuration."""
    paths = config.get("paths", {})
    if use_sample:
        sample_path = paths.get("catalogue_sample")
        if not sample_path or not os.path.exists(sample_path):
            raise FileNotFoundError(
                f"Sample catalogue file does not exist: '{sample_path}'"
            )
        return sample_path

    if prefer_external:
        ext_path = paths.get("catalogue_external")
        if ext_path and os.path.exists(ext_path):
            return ext_path

    primary_path = paths.get("catalogue")
    if primary_path and os.path.exists(primary_path):
        return primary_path

    # Fallback to external or gold_brands if primary is unavailable
    for fallback_key in ("catalogue_external", "gold_brands"):
        fallback_path = paths.get(fallback_key)
        if fallback_path and os.path.exists(fallback_path):
            return fallback_path

    raise FileNotFoundError(
        f"No valid catalogue file found. Checked configured path: '{primary_path}'"
    )


def load_catalogue(path: str) -> pd.DataFrame:
    """Load a medicine catalogue CSV, clean names, and deduplicate deterministically."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Catalogue file does not exist: '{path}'")

    df = pd.read_csv(path)
    columns = list(df.columns)
    brand_col = _resolve_column(columns, _BRAND_COLUMNS)
    gen_col = _resolve_column(columns, _GENERIC_COLUMNS)

    if not brand_col or not gen_col:
        raise ValueError(f"Columns not found. Available columns: {columns}")

    df = df.copy()
    df["generic"] = df[gen_col].fillna("").astype(str)
    df["brand_clean"] = df[brand_col].apply(clean_name)
    df["generic_clean"] = df["generic"].apply(clean_name)
    df = df[(df["brand_clean"] != "") & (df["generic_clean"] != "")]
    df = df.drop_duplicates(subset=["brand_clean", "generic_clean"])
    df = df.sort_values(by=["brand_clean", "generic_clean"], kind="mergesort").reset_index(
        drop=True
    )
    return df


def split_combo(generic_text: Any) -> list[str]:
    """Split a combination generic string into unique cleaned component names."""
    if not isinstance(generic_text, str):
        return []
    parts = [generic_text]
    for sep in SEPARATORS:
        new_parts = []
        for p in parts:
            new_parts.extend(p.split(sep))
        parts = new_parts
    cleaned = [clean_name(p) for p in parts if clean_name(p)]
    return list(dict.fromkeys(cleaned))


def expand_catalogue(df: pd.DataFrame, generic_col: str = "generic") -> pd.DataFrame:
    """Expand multi-ingredient catalogue rows into one row per (brand_clean, generic_clean)."""
    if df.empty:
        return pd.DataFrame(columns=_EXPANDED_COLUMNS)

    rows = []
    for combo_id, (_, r) in enumerate(df.iterrows()):
        brand_clean = str(r["brand_clean"]).strip()
        if not brand_clean:
            continue
        components = split_combo(r[generic_col])
        for c in components:
            rows.append({
                "brand_clean": brand_clean,
                "generic_clean": c,
                "combo_id": combo_id,
                "combo_size": len(components),
            })

    if not rows:
        return pd.DataFrame(columns=_EXPANDED_COLUMNS)

    expanded = pd.DataFrame(rows, columns=_EXPANDED_COLUMNS)
    expanded = expanded.drop_duplicates(
        subset=["brand_clean", "generic_clean"]
    ).sort_values(by=["brand_clean", "generic_clean"], kind="mergesort").reset_index(
        drop=True
    )
    return expanded


def get_catalogue_stats(expanded_df: pd.DataFrame) -> dict[str, int]:
    """Compute exact summary counts for an expanded catalogue DataFrame."""
    if expanded_df.empty:
        return {
            "total_rows": 0,
            "unique_brands": 0,
            "unique_generics": 0,
            "combo_brands": 0,
        }

    combo_brands = int(
        expanded_df.loc[expanded_df["combo_size"] > 1, "brand_clean"].nunique()
    )
    return {
        "total_rows": int(len(expanded_df)),
        "unique_brands": int(expanded_df["brand_clean"].nunique()),
        "unique_generics": int(expanded_df["generic_clean"].nunique()),
        "combo_brands": combo_brands,
    }


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Load, clean, and expand a medicine brand-to-generic catalogue."
    )
    parser.add_argument("--sample", action="store_true", help="Use the 7-row sample catalogue.")
    parser.add_argument(
        "--prefer-external",
        action="store_true",
        help="Prefer the external full medicine.csv catalogue when present.",
    )
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml.")
    parser.add_argument(
        "--output",
        default="data/interim/catalogue_expanded.csv",
        help="Output path for the expanded catalogue CSV.",
    )
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        raw_path = resolve_catalogue_path(
            config, use_sample=args.sample, prefer_external=args.prefer_external
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)

    out_dir = os.path.dirname(args.output)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    cat_df = load_catalogue(raw_path)
    expanded_df = expand_catalogue(cat_df)
    stats = get_catalogue_stats(expanded_df)

    expanded_df.to_csv(args.output, index=False)
    print(f"Loaded catalogue from {raw_path}")
    print(f"Saved cleaned catalogue to {args.output} ({stats})")