import os, sys, glob, re
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.pagesizes import A4

pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
pdfmetrics.registerFont(UnicodeCIDFont("HeiseiMin-W3"))

def wrap(text, font, size, max_width, c):
    lines = []
    cur = ""
    for ch in text:
        if c.stringWidth(cur + ch, font, size) > max_width:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines

def md_to_pdf(md_path, pdf_path):
    with open(md_path, "r", encoding="utf-8") as f:
        text = f.read()
    title = os.path.splitext(os.path.basename(md_path))[0]
    c = canvas.Canvas(pdf_path, pagesize=A4)
    W, H = A4
    margin = 50
    y = H - margin
    c.setFont("HeiseiKakuGo-W5", 16)
    c.drawString(margin, y, title)
    y -= 28
    c.setFont("HeiseiMin-W3", 11)
    max_w = W - 2*margin
    for raw in text.splitlines():
        line = raw.rstrip()
        # strip markdown
        line = re.sub(r"^\s*[#\*\-]+\s*", "", line)
        line = line.replace("**", "")
        if not line.strip():
            y -= 8
            if y < margin:
                c.showPage(); c.setFont("HeiseiMin-W3", 11); y = H - margin
            continue
        for wl in wrap(line, "HeiseiMin-W3", 11, max_w, c):
            if y < margin:
                c.showPage(); c.setFont("HeiseiMin-W3", 11); y = H - margin
            c.drawString(margin, y, wl)
            y -= 15
    c.save()

d = sys.argv[1]
for md in glob.glob(os.path.join(d, "*.md")):
    pdf = md[:-3] + ".pdf"
    md_to_pdf(md, pdf)
    print("Generated:", pdf)