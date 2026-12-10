"""Build the blind review page and the mobile pharmacist form from the 200-page set.

    python tools/build_review_assets.py --dataset <Dataset/Dataset> --pages 7,9,10,...

Writes <dataset>/Prescription_review.html (open it next to the images folder) and
tools/pharmacist_form/{data.json,img/} for the hosted mobile form. The page images
come from the dataset and are not stored in this repository.
"""
import argparse
import json
import os

import pandas as pd
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("--dataset", required=True, help="folder holding images/ and labels/")
ap.add_argument("--readings", default="results/recognition/claude_pages_chat.csv")
ap.add_argument("--pages", required=True, help="comma-separated page numbers for the pharmacist form")
ap.add_argument("--pharm", default="docs/pharmacist")
a = ap.parse_args()
IMG, LAB = os.path.join(a.dataset, "images"), os.path.join(a.dataset, "labels")
files = {os.path.splitext(f)[0]: f for f in os.listdir(IMG)}
m = pd.read_csv(a.readings, keep_default_na=False)
m["not_medicine"] = m.not_medicine.astype(str) == "True"


def boxes(n):
    out = []
    for line in open(os.path.join(LAB, f"{n}.txt")):
        p = line.split()
        if len(p) == 5:
            _, cx, cy, w, h = map(float, p)
            out.append((cy, cx, w, h))
    return sorted(out)


pages = []
for n in range(1, 201):
    rr = m[m.rx_id == f"R_{n:03d}"].sort_values("position")
    bx = [{"p": int(r.position), "x": round(cx - w / 2, 5), "y": round(cy - h / 2, 5), "w": round(w, 5),
           "h": round(h, 5), "c": r.reading, "b": r.matched_brand, "g": r.matched_generic, "nm": int(r.not_medicine)}
          for (cy, cx, w, h), r in zip(boxes(n), rr.itertuples())]
    pages.append({"n": n, "f": files[str(n)], "boxes": bx})
tpl = open("tools/review_template.html", encoding="utf-8").read()
data = json.dumps(pages, ensure_ascii=False).replace("<", "\\u003c")
open(os.path.join(a.dataset, "Prescription_review.html"), "w", encoding="utf-8").write(tpl.replace("__DATA__", data))

# mobile form data
P = [int(x) for x in a.pages.split(",")]
os.makedirs("tools/pharmacist_form/img", exist_ok=True)
A = []
for pg in pages:
    if pg["n"] not in P:
        continue
    im = Image.open(os.path.join(IMG, pg["f"])).convert("RGB")
    im.thumbnail((1500, 1500))
    im.save(f"tools/pharmacist_form/img/p{pg['n']:03d}.jpg", "JPEG", quality=74)
    A.append({"n": pg["n"], "img": f"img/p{pg['n']:03d}.jpg", "iw": im.size[0], "ih": im.size[1],
              "b": [[b["p"], b["x"], b["y"], b["w"], b["h"], b["c"], b["b"], b["g"], b["nm"]] for b in pg["boxes"]]})
R = a.pharm + "/"
s6 = pd.read_csv(R + "06_gemini_misread_review_v2.csv", keep_default_na=False)
s2 = pd.read_csv(R + "02_misread_risk_review_v2.csv", keep_default_na=False)
s1 = pd.read_csv(R + "01_brand_verification.csv", keep_default_na=False)
s5 = pd.read_csv(R + "05_unknown_pairs_review.csv", keep_default_na=False)
B = [{"i": i + 1, "img": f"img/w{i + 1:02d}.jpg", "written": r.written_brand, "ig": r.intended_generic,
      "iu": r.intended_used_for, "read": r.gemini_read, "rb": r.resolved_brand, "dg": r.dispensed_generic,
      "du": r.dispensed_used_for, "rx": r.example_prescription, "seen": int(r.times_seen)} for i, r in enumerate(s6.itertuples())]
C = [{"i": i + 1, "written": r.gold_brand, "ig": r.intended_generic, "iu": r.intended_used_for, "read": r.example_misreading,
      "rb": r.resolved_brand, "dg": r.dispensed_generic, "du": r.dispensed_used_for, "rx": r.example_prescription,
      "add": r.example_added, "lost": r.example_lost, "seen": int(r.times_seen)} for i, r in enumerate(s2.itertuples())]
D = [{"i": i + 1, "brand": r.brand, "ours": r.our_generic, "cat": r.catalogue_generic, "flag": r.check_first}
     for i, r in enumerate(s1.itertuples())]
E = [{"i": i + 1, "a": r.drug_a, "b": r.drug_b} for i, r in enumerate(s5.itertuples())]
json.dump({"A": A, "B": B, "C": C, "D": D, "E": E}, open("tools/pharmacist_form/data.json", "w", encoding="utf-8"),
          ensure_ascii=False, separators=(",", ":"))
print(f"review page: {len(pages)} pages; form: {len(A)} prescriptions, {len(B)}+{len(C)} misreads, {len(D)} brands, {len(E)} pairs")
print("Note: tools/pharmacist_form/img/w*.jpg (RxHandBD crops behind sheet 06) are copied separately.")
