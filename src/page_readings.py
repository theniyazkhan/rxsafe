"""Readings of the 200 real prescription pages: build, match, and score.

The 200-page set (images + YOLO medicine-name boxes) is cropped with
``python -m src.recognize crop``. Each crop is then read by one or more readers:

  gemini   python -m src.recognize run                    -> results/recognition/gemini_pages.csv
  claude   python -m src.recognize run --engine claude --out results/recognition/claude_pages.csv
  human    the blind review page (tools/review_template.html) -> human_readings_200_pages.csv

``results/recognition/claude_pages_chat.csv`` holds a first Claude reading made in an
interactive session from numbered contact sheets (``sheets`` below): 24 crops per
image, read without seeing any label. It is not an API run and cannot be re-run
exactly; the ``--engine claude`` API run is the reproducible equivalent.

Commands
  python -m src.page_readings sheets  [--index data/interim/crops_index.csv]
  python -m src.page_readings match   --readings <label|text file> [--out ...]
  python -m src.page_readings score   --human human_readings_200_pages.csv \
                                       --reader results/recognition/gemini_pages.csv ...
"""

from __future__ import annotations

import argparse
import os
import re

import pandas as pd

from src.catalogue import clean_name

FORM_WORDS = (r"\b(suppository|suppo|cream|ointment|oint|gel|lotion|drop|drops|nasal|eye|syrup|syp|"
              r"tab|cap|inj|powder|shampoo|bar|solution|spray|oral)\b")
NOT_MEDICINE = re.compile(r"^(diet|npo|monitor|nostrils|endoscopy|colonoscopy|i/v|ng tube|fluid|nebuliz|"
                          r"op-np|np-op|np suction|\d|@|pump|\(|1 tsf|\(bangla)", re.I)


def label(df: pd.DataFrame) -> pd.Series:
    return df.rx_id.str[2:].str.lstrip("0") + "-" + df.position.astype(str)


def sheets(index_csv: str, out_dir: str = "data/interim/sheets", cols: int = 3, rows: int = 8) -> None:
    """Numbered contact sheets of crops (label 'page-position'), 24 per image."""
    from PIL import Image, ImageDraw

    idx = pd.read_csv(index_csv)
    idx["label"] = label(idx)
    os.makedirs(out_dir, exist_ok=True)
    W, H, per = 440, 120, cols * rows
    for n, s in enumerate(range(0, len(idx), per)):
        sheet = Image.new("RGB", (W * cols, H * rows), "white")
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(idx.iloc[s:s + per].itertuples()):
            im = Image.open(r.crop_path).convert("RGB")
            im.thumbnail((W - 70, H - 8))
            x, y = (i % cols) * W, (i // cols) * H
            sheet.paste(im, (x + 66, y + 4))
            d.text((x + 3, y + 50), r.label, fill="red")
        sheet.save(os.path.join(out_dir, f"sheet_{n:02d}.png"))
    print(f"{len(idx)} crops on {n + 1} sheets in {out_dir}")


def normaliser_match(names: pd.Series, not_med: pd.Series):
    """Stage N on each reading; retries without dosage-form words, then the first word."""
    from src.normalize import CatalogueNormalizer

    norm = CatalogueNormalizer("data/processed/catalogue_bd.csv", threshold=0.85)
    brands, gens = [], []
    for s, nm in zip(names, not_med):
        b = g = ""
        if not nm and s:
            s = s.split(" / ")[0]
            for q in (s, re.sub(FORM_WORDS, "", s, flags=re.I).strip(), s.split(" ")[0]):
                if not q:
                    continue
                o = norm.normalize(q)
                if not o["abstained"] and o["matched_brand"]:
                    b, g = o["matched_brand"], " + ".join(o["matched_generic"])
                    break
        brands.append(b)
        gens.append(g)
    return brands, gens


def match(readings: str, index_csv: str, out: str) -> None:
    """Join 'label|text' readings to the crop index, flag unsure/not-medicine, run Stage N."""
    idx = pd.read_csv(index_csv)
    idx["label"] = label(idx)
    r = pd.read_csv(readings, sep="|", names=["label", "reading"], dtype=str)
    m = idx.merge(r, on="label", how="left").fillna({"reading": ""})
    m["unsure"] = m.reading.str.contains(r"\?")
    name = m.reading.str.replace("?", "", regex=False).str.strip()
    m["not_medicine"] = name.str.match(NOT_MEDICINE)
    m["matched_brand"], m["matched_generic"] = normaliser_match(name, m.not_medicine)
    m.drop(columns=["label"]).to_csv(out, index=False)
    med = m[~m.not_medicine]
    print(f"{len(m)} boxes, {len(med)} medicine names, unsure {med.unsure.mean():.0%}, "
          f"matched to a generic {(med.matched_generic != '').mean():.0%} -> {out}")


def _cer(a: str, b: str) -> float:
    a, b = clean_name(a), clean_name(b)
    if not b:
        return float("nan")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / len(b)


def score(human_csv: str, readers: list[str], out: str = "results/tables/pages_reader_scores.csv") -> None:
    """Score each reader against the human reading, name by name, on medicine boxes only."""
    h = pd.read_csv(human_csv, keep_default_na=False, encoding="utf-8-sig")
    h = h[(h.human_reading != "") & (h.not_medicine != "Y")][["rx_id", "position", "human_reading"]]
    h_names = h.human_reading.tolist()
    _, h["human_generic"] = normaliser_match(pd.Series(h_names), pd.Series([False] * len(h)))
    rows = []
    for path in readers:
        r = pd.read_csv(path, keep_default_na=False)
        col = "vlm_text" if "vlm_text" in r else "reading" if "reading" in r else "claude_reading"
        m = h.merge(r[["rx_id", "position", col]], on=["rx_id", "position"], how="left").fillna({col: ""})
        _, m["reader_generic"] = normaliser_match(m[col], pd.Series([False] * len(m)))
        exact = (m[col].map(clean_name) == m.human_reading.map(clean_name)).mean()
        cer = m.apply(lambda x: _cer(x[col], x.human_reading), axis=1).mean()
        both = m.human_generic != ""
        same_drug = (m.reader_generic[both] == m.human_generic[both]).mean()
        wrong_drug = ((m.reader_generic != "") & (m.reader_generic != m.human_generic) & both).mean()
        rows.append({"reader": os.path.basename(path), "names": len(m), "exact": round(exact, 3),
                     "cer": round(cer, 3), "same_generic": round(same_drug, 3),
                     "different_real_drug": round(wrong_drug, 3)})
    res = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    res.to_csv(out, index=False)
    print(res.to_string(index=False))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheets")
    s.add_argument("--index", default="data/interim/crops_index.csv")
    m = sub.add_parser("match")
    m.add_argument("--readings", required=True)
    m.add_argument("--index", default="data/interim/crops_index.csv")
    m.add_argument("--out", default="results/recognition/claude_pages_chat.csv")
    c = sub.add_parser("score")
    c.add_argument("--human", required=True)
    c.add_argument("--reader", nargs="+", required=True)
    a = ap.parse_args()
    if a.cmd == "sheets":
        sheets(a.index)
    elif a.cmd == "match":
        match(a.readings, a.index, a.out)
    else:
        score(a.human, a.reader)


if __name__ == "__main__":
    main()
