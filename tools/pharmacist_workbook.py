"""Fillable PDF workbook: each prescription beside the AI readings, with scoring fields.

    python tools/pharmacist_workbook.py --images <Dataset/images> --labels <Dataset/labels> \
        --readings results/recognition/claude_pages_chat.csv --pages 7,9,10 --out workbook.pdf
"""
import argparse
import io, os, sys
import pandas as pd
from PIL import Image
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors
from reportlab.pdfgen import canvas

ap = argparse.ArgumentParser()
ap.add_argument('--images', required=True); ap.add_argument('--labels', required=True)
ap.add_argument('--readings', default='results/recognition/claude_pages_chat.csv')
ap.add_argument('--pages', required=True); ap.add_argument('--out', default='pharmacist_review_workbook.pdf')
A_ = ap.parse_args()
IMG, LAB, OUT = A_.images, A_.labels, A_.out
PAGES = [int(x) for x in A_.pages.split(',')]

INK = colors.HexColor('#16233A'); MUTED = colors.HexColor('#5B6474'); LINE = colors.HexColor('#C9C4B8')
ACC = colors.HexColor('#B4441A'); OK = colors.HexColor('#1F6F43'); TINT = colors.HexColor('#F3F1EC')
W, H = landscape(A4)

reads = pd.read_csv(A_.readings, keep_default_na=False).rename(columns={'reading': 'claude_text', 'matched_generic': 'generic'})
files = {os.path.splitext(f)[0]: f for f in os.listdir(IMG)}


def boxes(n):
    b = []
    for line in open(f'{LAB}/{n}.txt'):
        p = line.split()
        if len(p) == 5:
            _, cx, cy, w, h = map(float, p)
            b.append((cy, cx, w, h))
    return sorted(b)


def jpeg(im, maxside, q=72):
    im = im.convert('RGB')
    im.thumbnail((maxside, maxside))
    buf = io.BytesIO(); im.save(buf, 'JPEG', quality=q); buf.seek(0)
    return ImageReader(buf), im.size


def wrap(c, text, font, size, width):
    words, lines, cur = str(text).split(), [], ''
    for w_ in words:
        t = (cur + ' ' + w_).strip()
        if c.stringWidth(t, font, size) <= width:
            cur = t
        else:
            if cur: lines.append(cur)
            cur = w_
    if cur: lines.append(cur)
    return lines


c = canvas.Canvas(OUT, pagesize=landscape(A4))
c.setTitle('Prescription review workbook (RxSafe thesis)')
c.setAuthor('Niyaz Ahmad Khan, Eshrath Jahan Esha')
form = c.acroForm

# ---------------- cover / instructions ----------------
def cover():
    c.setFillColor(INK); c.setFont('Helvetica-Bold', 22)
    c.drawString(48, H - 70, 'Prescription review workbook')
    c.setFont('Helvetica', 12); c.setFillColor(MUTED)
    c.drawString(48, H - 92, f'RxSafe thesis, Metropolitan University, Sylhet  ·  {len(PAGES)} prescriptions  ·  pharmacist validation')
    y = H - 130
    blocks = [
        ('What this is', [
            'Each spread shows one de-identified handwritten prescription on the left. On the right, every boxed medicine name '
            'is listed with what an AI reader (a vision-language model) read, and the drug our software matched it to. '
            'Your scores are the reference standard the thesis measures the software against.',
        ]),
        ('For each medicine name (one row per box)', [
            'Read the handwriting in the crop yourself first, then look at the AI reading.',
            'Mark "OK" if the AI reading names the same medicine, "No" if it is wrong, or "?" if the handwriting cannot be read.',
            'If it is wrong, type the correct name in "Correct name" (brand as written, or generic).',
            'Harm 0-4: if the drug in the "matched drug" column were dispensed instead of the intended one, how serious could it be? '
            'Rate potential severity for a typical patient on this prescription (you can use the diagnosis written on the page). '
            '0 none, 1 minor, 2 moderate (needs monitoring/change), 3 serious, 4 potentially life-threatening. Type NA if not applicable '
            '(reading correct, or no drug matched).',
        ]),
        ('For each prescription (box at the bottom right)', [
            'Interactions: list up to three clinically relevant drug-drug interactions between medicines on this page, '
            'with severity (type Major, Moderate or Minor), as you would flag them in practice.',
            'Legibility of the page: 1 clear, 2 readable with effort, 3 largely guessed. Notes: anything else (patient factors, '
            'pharmacokinetic concerns, wrong dose, duplicate therapy).',
        ]),
        ('How to fill and return', [
            'Open this PDF in Adobe Acrobat Reader or Microsoft Edge, click into the fields, then save (Ctrl+S) and send the file back. '
            'Printing and writing by hand also works.',
            'Rows marked "not a medicine (AI)" are advice, diet or fluid rates; you can skip them unless they are actually a medicine.',
        ]),
    ]
    for head, paras in blocks:
        c.setFillColor(ACC); c.setFont('Helvetica-Bold', 12); c.drawString(48, y, head); y -= 17
        c.setFillColor(INK); c.setFont('Helvetica', 10.5)
        for p in paras:
            for i, line in enumerate(wrap(c, p, 'Helvetica', 10.5, W - 110)):
                if i == 0: c.drawString(50, y, '•')
                c.drawString(62, y, line)
                y -= 14
            y -= 4
        y -= 8
    c.setFillColor(MUTED); c.setFont('Helvetica', 9)
    c.drawString(48, 36, 'Scoring potential severity without patient outcome data follows Dean & Barber (1999), Am J Health-Syst Pharm 56(1):57-62.')
    c.showPage()


cover()

# ---------------- one spread per prescription ----------------
RX = 438            # right panel x
RW = W - RX - 24    # right panel width
COLS = [('#', 14), ('Crop', 84), ('AI reading  →  matched drug', 118), ('OK  No  ?', 52), ('Correct name', 74), ('Harm 0-4', 38)]
ROW = 30
MAXROWS = 11
SEV = ['', 'Major', 'Moderate', 'Minor']
HARM = ['', '0', '1', '2', '3', '4', 'NA']


def header(n, part, parts):
    c.setFillColor(INK); c.setFont('Helvetica-Bold', 13)
    c.drawString(RX, H - 34, f'Prescription {n}' + (f'  (part {part} of {parts})' if parts > 1 else ''))
    c.setFont('Helvetica', 8.5); c.setFillColor(MUTED)
    c.drawRightString(W - 24, H - 34, 'Read the crop first, then compare with the AI reading')


def left_image(src, bx):
    im = Image.open(src)
    W0, H0 = im.size
    ir, (w, h) = jpeg(im, 1100)
    maxw, maxh = RX - 40, H - 48
    s = min(maxw / w, maxh / h)
    dw, dh = w * s, h * s
    x0, y0 = 20, H - 24 - dh
    c.drawImage(ir, x0, y0, dw, dh)
    c.setStrokeColor(LINE); c.setLineWidth(0.6); c.rect(x0, y0, dw, dh)
    c.setStrokeColor(ACC); c.setLineWidth(1.1)
    for i, (cy, cx, bw, bh) in enumerate(bx, 1):
        rx, ry = x0 + (cx - bw / 2) * dw, y0 + (1 - cy - bh / 2) * dh
        c.rect(rx, ry, bw * dw, bh * dh)
        c.setFillColor(ACC); c.rect(rx - 1, ry + bh * dh, 14, 9, stroke=0, fill=1)
        c.setFillColor(colors.white); c.setFont('Helvetica-Bold', 7); c.drawCentredString(rx + 6, ry + bh * dh + 2, str(i))
    return im


def table(n, im, rows):
    W0, H0 = im.size
    y = H - 58
    x = RX
    c.setFillColor(TINT); c.rect(RX, y - 4, RW, 16, stroke=0, fill=1)
    c.setFillColor(MUTED); c.setFont('Helvetica-Bold', 7.5)
    for name, w in COLS:
        c.drawString(x + 2, y + 1, name); x += w
    y -= 6
    for (pos, (cy, cx, bw, bh), r) in rows:
        y -= ROW
        c.setStrokeColor(LINE); c.setLineWidth(0.4); c.line(RX, y, RX + RW, y)
        x = RX
        c.setFillColor(INK); c.setFont('Helvetica-Bold', 9); c.drawString(x + 3, y + 11, str(pos)); x += COLS[0][1]
        # crop
        box = (max(0, int((cx - bw / 2 - 0.005) * W0)), max(0, int((cy - bh / 2 - 0.005) * H0)),
               min(W0, int((cx + bw / 2 + 0.005) * W0)), min(H0, int((cy + bh / 2 + 0.005) * H0)))
        cr = im.crop(box); ir, (cw, ch) = jpeg(cr, 360, 80)
        s = min((COLS[1][1] - 4) / cw, (ROW - 4) / ch)
        c.drawImage(ir, x + 2, y + 2, cw * s, ch * s); x += COLS[1][1]
        # AI reading
        nm = str(r.not_medicine) == 'True'
        c.setFillColor(INK); c.setFont('Helvetica-Bold', 8)
        txt = r.claude_text if len(r.claude_text) < 30 else r.claude_text[:28] + '…'
        c.drawString(x + 2, y + 18, txt)
        c.setFont('Helvetica', 7)
        if nm:
            c.setFillColor(MUTED); c.drawString(x + 2, y + 8, 'not a medicine (AI)')
        elif r.generic:
            c.setFillColor(OK)
            g = f'→ {r.matched_brand} ({r.generic})'
            c.drawString(x + 2, y + 8, g if c.stringWidth(g, 'Helvetica', 7) < COLS[2][1] - 4 else g[:34] + '…')
        else:
            c.setFillColor(ACC); c.drawString(x + 2, y + 8, '→ no drug matched')
        x += COLS[2][1]
        # OK / No / ? radios
        for j, val in enumerate(['OK', 'No', 'Unreadable']):
            form.radio(name=f'p{n}_{pos}_read', value=val, selected=False, x=x + 3 + j * 17, y=y + 9, size=11,
                       buttonStyle='circle', borderColor=MUTED, fillColor=colors.white, textColor=INK, borderWidth=0.8,
                       tooltip=f'Prescription {n}, name {pos}: AI reading {val}')
        x += COLS[3][1]
        form.textfield(name=f'p{n}_{pos}_correct', x=x + 2, y=y + 6, width=COLS[4][1] - 4, height=16, fontSize=8,
                       borderColor=LINE, fillColor=colors.white, textColor=INK, borderWidth=0.6,
                       tooltip=f'Prescription {n}, name {pos}: correct name')
        x += COLS[4][1]
        form.textfield(name=f'p{n}_{pos}_harm', x=x + 2, y=y + 6, width=COLS[5][1] - 4, height=16,
                    fontSize=8, borderColor=LINE, fillColor=colors.white, textColor=INK, borderWidth=0.6,
                    tooltip=f'Prescription {n}, name {pos}: harm 0-4 if the matched drug were dispensed')
    return y


def page_section(n, ytop):
    y = ytop - 18
    c.setFillColor(ACC); c.setFont('Helvetica-Bold', 9.5); c.drawString(RX, y, 'This prescription')
    c.setFillColor(MUTED); c.setFont('Helvetica', 7.5)
    c.drawString(RX + 92, y, 'interactions you would flag (drug A, drug B, severity)')
    for i in range(3):
        y -= 21
        form.textfield(name=f'p{n}_ddi{i+1}_a', x=RX, y=y, width=130, height=16, fontSize=8, borderColor=LINE,
                       fillColor=colors.white, textColor=INK, borderWidth=0.6, tooltip=f'Prescription {n}: interaction {i+1}, drug A')
        form.textfield(name=f'p{n}_ddi{i+1}_b', x=RX + 136, y=y, width=130, height=16, fontSize=8, borderColor=LINE,
                       fillColor=colors.white, textColor=INK, borderWidth=0.6, tooltip=f'Prescription {n}: interaction {i+1}, drug B')
        form.textfield(name=f'p{n}_ddi{i+1}_sev', x=RX + 272, y=y, width=72, height=16, fontSize=8,
                    borderColor=LINE, fillColor=colors.white, textColor=INK, borderWidth=0.6,
                    tooltip=f'Prescription {n}: interaction {i+1}, severity')
    y -= 22
    c.setFillColor(INK); c.setFont('Helvetica', 8); c.drawString(RX, y + 5, 'Legibility 1-3')
    form.textfield(name=f'p{n}_legibility', x=RX + 64, y=y, width=34, height=16,
                fontSize=8, borderColor=LINE, fillColor=colors.white, textColor=INK, borderWidth=0.6,
                tooltip=f'Prescription {n}: legibility')
    c.drawString(RX + 108, y + 5, 'Notes')
    form.textfield(name=f'p{n}_notes', x=RX + 136, y=y - 16, width=RW - 136, height=32, fontSize=8, borderColor=LINE,
                   fillColor=colors.white, textColor=INK, borderWidth=0.6, fieldFlags='multiline',
                   tooltip=f'Prescription {n}: notes')


for n in PAGES:
    bx = boxes(n)
    rr = reads[reads.rx_id == f'R_{n:03d}'].sort_values('position')
    rows = [(int(r.position), b, r) for b, r in zip(bx, rr.itertuples())]
    chunks = [rows[i:i + MAXROWS] for i in range(0, len(rows), MAXROWS)] or [[]]
    for k, ch in enumerate(chunks, 1):
        im = left_image(f'{IMG}/{files[str(n)]}', bx)
        header(n, k, len(chunks))
        y = table(n, im, ch)
        if k == len(chunks):
            page_section(n, y)
        c.setFillColor(MUTED); c.setFont('Helvetica', 7)
        c.drawRightString(W - 24, 14, f'RxSafe pharmacist review  ·  prescription {n}')
        c.showPage()
c.save()
print('ok', OUT)
