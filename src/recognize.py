"""Stage R: medicine-name recognition with a vision-language model (Gemini).

Runs on YOUR laptop (needs internet + a free Gemini API key from
https://aistudio.google.com/apikey). Set it once per terminal:
    Windows PowerShell:  $env:GEMINI_API_KEY = "your-key"
    bash:                export GEMINI_API_KEY=your-key
Install:  pip install google-genai pillow

Commands
--------
1. Crop medicine-name boxes from the 200-page dataset (YOLO labels):
   python -m src.recognize crop --images data/raw/prescriptions_200/images \
          --labels data/raw/prescriptions_200/labels

2. Read the crops with Gemini (resumable: re-run to continue after rate limits):
   python -m src.recognize run --index data/interim/crops_index.csv \
          --out results/recognition/gemini_pages.csv

   Add --engine claude (and ANTHROPIC_API_KEY) to run the same crops through Claude
   instead, e.g. --out results/recognition/claude_pages.csv

3. Read RxHandBD medicine-name crops (gold labels, so CER is measurable):
   python -m src.recognize rxhandbd --dir "C:/Users/<you>/Downloads/RxHand Original" --limit 600

4. Score predictions against gold and save the confusion model used by inject.py:
   python -m src.recognize score --pred results/recognition/gemini_rxhandbd.csv

5. Make the hand-correction sheet for the 200 pages (gold transcription):
   python -m src.recognize goldsheet --pred results/recognition/gemini_pages.csv
   -> data/processed/rx_drugs_real_TODO.csv. Fill `gold_brand` by looking at each
   crop yourself (do not just accept Gemini's reading), then save as
   data/processed/rx_drugs_real.csv.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import time

import pandas as pd

DEFAULT_MODEL = os.environ.get("RXSAFE_VLM_MODEL", "gemini-3.5-flash-lite")


# ----------------------------------------------------------------------------
# Cropping
# ----------------------------------------------------------------------------

def crop_boxes(images_dir: str, labels_dir: str, out_dir: str = "data/interim/crops",
               pad: float = 0.01) -> pd.DataFrame:
    """Cut every YOLO box into its own PNG, ordered top-to-bottom per page."""
    from PIL import Image

    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for lab in sorted(glob.glob(os.path.join(labels_dir, "*.txt")),
                      key=lambda p: (len(p), p)):
        stem = os.path.splitext(os.path.basename(lab))[0]
        if stem == "classes":
            continue
        imgs = [p for p in glob.glob(os.path.join(images_dir, stem + ".*"))]
        if not imgs:
            continue
        im = Image.open(imgs[0]).convert("RGB")
        W, H = im.size
        boxes = []
        with open(lab, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) != 5:
                    continue
                _, cx, cy, w, h = map(float, parts)
                boxes.append((cy, cx, w, h))
        for pos, (cy, cx, w, h) in enumerate(sorted(boxes), start=1):
            x0 = max(0, int((cx - w / 2 - pad) * W))
            x1 = min(W, int((cx + w / 2 + pad) * W))
            y0 = max(0, int((cy - h / 2 - pad) * H))
            y1 = min(H, int((cy + h / 2 + pad) * H))
            path = os.path.join(out_dir, f"rx{int(stem):03d}_{pos:02d}.png")
            im.crop((x0, y0, x1, y1)).save(path)
            rows.append({"rx_id": f"R_{int(stem):03d}", "position": pos,
                         "crop_path": path.replace("\\", "/")})
    df = pd.DataFrame(rows)
    df.to_csv("data/interim/crops_index.csv", index=False)
    print(f"{len(df)} crops from {df.rx_id.nunique() if len(df) else 0} pages")
    return df


# ----------------------------------------------------------------------------
# Gemini wrapper
# ----------------------------------------------------------------------------

class GeminiRecognizer:
    """recognize(image_path) -> string, via the google-genai SDK."""

    def __init__(self, model: str = DEFAULT_MODEL,
                 prompt_file: str = "prompts/vlm_crop.txt") -> None:
        from google import genai  # pip install google-genai

        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Set GEMINI_API_KEY first (see module docstring).")
        self.client = genai.Client(api_key=key)
        self.model = model
        with open(prompt_file, encoding="utf-8") as f:
            self.prompt = f.read()

    def recognize(self, image_path: str, retries: int = 12) -> str:
        from PIL import Image

        img = Image.open(image_path)
        delay = 4.0
        for attempt in range(retries):
            try:
                resp = self.client.models.generate_content(
                    model=self.model, contents=[img, self.prompt])
                return (resp.text or "").strip().splitlines()[0].strip(" \"'`")
            except Exception as e:  # rate limit / transient
                msg = str(e)
                if "404" in msg or "NOT_FOUND" in msg or "API key not valid" in msg \
                        or "PERMISSION_DENIED" in msg:
                    raise SystemExit(f"Stopping (not a temporary error): {msg[:300]}\n"
                                     "If the model name is retired, rerun with --model <new name>.")
                if "PerDay" in msg or "per day" in msg.lower():
                    raise SystemExit("Daily free-tier quota used up. Progress is saved; "
                                     "run the same command again tomorrow to continue.")
                if attempt == retries - 1:
                    raise
                print(f"  retry {attempt + 1} after error: {str(e)[:80]}")
                time.sleep(delay)
                delay = min(delay * 2, 120.0)
        return ""



class ClaudeRecognizer:
    """Same interface as GeminiRecognizer, via the Anthropic API (pip install anthropic).

    Set ANTHROPIC_API_KEY. Uses the same prompt file as the Gemini run, so the two
    recognisers see identical instructions.
    """

    def __init__(self, model: str = "claude-opus-5-5",
                 prompt_file: str = "prompts/vlm_crop.txt") -> None:
        import anthropic

        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("Set ANTHROPIC_API_KEY first.")
        self.client = anthropic.Anthropic()
        self.model = model
        with open(prompt_file, encoding="utf-8") as f:
            self.prompt = f.read()

    def recognize(self, image_path: str, retries: int = 8) -> str:
        import base64
        import mimetypes

        mime = mimetypes.guess_type(image_path)[0] or "image/png"
        data = base64.b64encode(open(image_path, "rb").read()).decode()
        delay = 4.0
        for attempt in range(retries):
            try:
                msg = self.client.messages.create(
                    model=self.model, max_tokens=64, temperature=0,
                    messages=[{"role": "user", "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}},
                        {"type": "text", "text": self.prompt}]}])
                text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
                return text.strip().splitlines()[0].strip(" \"'`") if text.strip() else ""
            except Exception as e:  # rate limit / overload
                if attempt == retries - 1:
                    raise
                print(f"  retry {attempt + 1} after error: {str(e)[:80]}")
                time.sleep(delay)
                delay = min(delay * 2, 120.0)
        return ""


def make_recognizer(engine: str, model: str | None):
    if engine == "claude":
        return ClaudeRecognizer(model=model or "claude-opus-5-5")
    return GeminiRecognizer(model=model or DEFAULT_MODEL)

def run_batch(index_csv: str, out_csv: str, path_col: str = "crop_path",
              model: str | None = None, sleep: float = 4.5, engine: str = "gemini") -> None:
    """Resumable batch run. Free tier: ~10-15 requests/min, hence the sleep."""
    idx = pd.read_csv(index_csv)
    done = set()
    if os.path.exists(out_csv):
        done = set(pd.read_csv(out_csv)[path_col])
    os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
    rec = make_recognizer(engine, model)
    model = rec.model
    todo = idx[~idx[path_col].isin(done)]
    print(f"{len(done)} done, {len(todo)} to go with {model}")
    for i, row in enumerate(todo.itertuples(), start=1):
        text = rec.recognize(getattr(row, path_col))
        out = {**row._asdict(), "vlm_text": text, "model": model}
        out.pop("Index", None)
        pd.DataFrame([out]).to_csv(out_csv, mode="a", index=False,
                                   header=not os.path.exists(out_csv))
        if i % 25 == 0:
            print(f"  {i}/{len(todo)}")
        time.sleep(sleep)


def rxhandbd_index(root: str, split: str = "all", limit: int | None = None,
                   medicines_only: bool = True, seed: int = 42) -> str:
    """Index RxHandBD word crops with their gold text.

    Handles both layouts: the original release (one Prescription_Labels.csv with
    columns Images, Text, and a folder of P####.jpg files) and split files
    (<split>_labels.csv). With ``medicines_only`` only labels that are a brand in
    the BD catalogue are kept, so CER is measured on medicine names, not on
    words such as "tab" or "diet". VLM recognition is zero-shot, so no train/test
    split is needed; a seeded random sample of ``limit`` crops is drawn.
    """
    from src.catalogue import clean_name

    files = (glob.glob(os.path.join(root, "**", f"{split}_labels.csv"), recursive=True)
             or glob.glob(os.path.join(root, "**", "Prescription_Labels.csv"), recursive=True))
    if not files:
        raise FileNotFoundError(f"No label CSV found under {root}")
    df = pd.read_csv(files[0], encoding="utf-8-sig")
    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")]
    cols = {c.strip().lower(): c for c in df.columns}
    fcol = next(cols[c] for c in cols if c in ("images", "filename", "file", "image", "image_name", "img", "path"))
    tcol = next(cols[c] for c in cols if c in ("text", "label", "word", "transcription", "name"))
    images = {os.path.basename(p).lower(): p.replace("\\", "/")
              for ext in ("jpg", "jpeg", "png")
              for p in glob.glob(os.path.join(root, "**", f"*.{ext}"), recursive=True)}
    df["crop_path"] = df[fcol].astype(str).str.strip().str.lower().map(images)
    df["gold"] = df[tcol].astype(str).str.strip()
    n_all = len(df)
    df = df.dropna(subset=["crop_path"])
    if medicines_only:
        cat = pd.read_csv("data/processed/catalogue_bd.csv", keep_default_na=False)
        gold = pd.read_csv("data/processed/gold_brands.csv")
        brands = set(cat["brand_clean"]) | {clean_name(b) for b in gold["brand"]}
        df = df[df["gold"].map(clean_name).isin(brands)]
    df = df[["crop_path", "gold"]]
    if limit and len(df) > limit:
        df = df.sample(n=limit, random_state=seed).sort_index()
    out = "data/interim/rxhandbd_index.csv"
    os.makedirs("data/interim", exist_ok=True)
    df.to_csv(out, index=False)
    print(f"{n_all} labels, {len(images)} images found; kept {len(df)} "
          f"{'medicine-name ' if medicines_only else ''}crops -> {out}")
    return out


# ----------------------------------------------------------------------------
# Scoring
# ----------------------------------------------------------------------------

def score(pred_csv: str, gold_col: str = "gold", pred_col: str = "vlm_text",
          out_json: str = "results/recognition/confusion_gemini.json") -> dict:
    from src.catalogue import clean_name
    from src.inject import ConfusionModel, cer, corpus_cer

    df = pd.read_csv(pred_csv, keep_default_na=False)
    pairs = [(clean_name(g), clean_name(p)) for g, p in zip(df[gold_col], df[pred_col])]
    pairs = [(g, p) for g, p in pairs if g]
    model = ConfusionModel.from_pairs(pairs)
    res = {
        "n": len(pairs),
        "corpus_cer": corpus_cer(pairs),
        "mean_word_cer": sum(cer(g, p) for g, p in pairs) / len(pairs),
        "word_accuracy": sum(g == p for g, p in pairs) / len(pairs),
        "op_weights": model.op_weights,
    }
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w") as f:
        json.dump({**res, "sub_table": model.sub_table}, f, indent=1)
    print(json.dumps(res, indent=2))
    return res


def goldsheet(pred_csv: str, out_csv: str = "data/processed/rx_drugs_real_TODO.csv") -> None:
    df = pd.read_csv(pred_csv, keep_default_na=False)
    df["gold_brand"] = ""
    df["notes"] = ""
    df[["rx_id", "position", "crop_path", "vlm_text", "gold_brand", "notes"]].to_csv(
        out_csv, index=False)
    print(f"Fill gold_brand in {out_csv}, then save as data/processed/rx_drugs_real.csv")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crop")
    c.add_argument("--images", default="data/raw/prescriptions_200/images")
    c.add_argument("--labels", default="data/raw/prescriptions_200/labels")
    r = sub.add_parser("run")
    r.add_argument("--index", default="data/interim/crops_index.csv")
    r.add_argument("--out", default="results/recognition/gemini_pages.csv")
    r.add_argument("--model", default=None)
    r.add_argument("--engine", choices=["gemini", "claude"], default="gemini")
    r.add_argument("--sleep", type=float, default=4.5)
    h = sub.add_parser("rxhandbd")
    h.add_argument("--dir", default="data/raw/rxhandbd")
    h.add_argument("--split", default="all")
    h.add_argument("--all-words", action="store_true",
                   help="keep non-medicine words too")
    h.add_argument("--limit", type=int, default=None)
    h.add_argument("--model", default=None)
    h.add_argument("--engine", choices=["gemini", "claude"], default="gemini")
    h.add_argument("--out", default=None)
    h.add_argument("--sleep", type=float, default=6.5)
    s = sub.add_parser("score")
    s.add_argument("--pred", default="results/recognition/gemini_rxhandbd.csv")
    g = sub.add_parser("goldsheet")
    g.add_argument("--pred", default="results/recognition/gemini_pages.csv")
    a = ap.parse_args()
    if a.cmd == "crop":
        crop_boxes(a.images, a.labels)
    elif a.cmd == "run":
        run_batch(a.index, a.out, model=a.model, sleep=a.sleep, engine=a.engine)
    elif a.cmd == "rxhandbd":
        idx = rxhandbd_index(a.dir, a.split, a.limit, medicines_only=not a.all_words)
        out = a.out or f"results/recognition/{a.engine}_rxhandbd.csv"
        run_batch(idx, out, model=a.model, sleep=a.sleep, engine=a.engine)
    elif a.cmd == "score":
        score(a.pred)
    elif a.cmd == "goldsheet":
        goldsheet(a.pred)


if __name__ == "__main__":
    main()
