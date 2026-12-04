"""Render report pages to PNG for proofreading.

    python render.py <pdf> <out_dir> grid          # contact sheets, 20 pages each
    python render.py <pdf> <out_dir> all [dpi]     # every page at dpi (default 110)
    python render.py <pdf> <out_dir> 3,7,12 [dpi]  # chosen pages
"""
import os
import sys
from pathlib import Path

PYLIB = os.environ.get(
    "REPORT_PYLIB",
    r"C:\Users\zeera\AppData\Local\Temp\claude\2807be3624b28799\10da95a6-9332-43f6-bbff-0c4f5369c859\scratchpad\pylib")
if os.path.isdir(PYLIB):
    sys.path.append(PYLIB)
import pymupdf  # noqa: E402
from PIL import Image  # noqa: E402

pdf, out, mode = sys.argv[1], sys.argv[2], sys.argv[3]
dpi = int(sys.argv[4]) if len(sys.argv) > 4 else 110
os.makedirs(out, exist_ok=True)
d = pymupdf.open(pdf)
print("pages", len(d))
if mode == "grid":
    per = 20
    for g in range(0, len(d), per):
        ims = []
        for i in range(g, min(g + per, len(d))):
            pix = d[i].get_pixmap(dpi=28)
            ims.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
        w, h = ims[0].size
        sheet = Image.new("RGB", (w * 5, h * 4), "white")
        for k, im in enumerate(ims):
            sheet.paste(im, ((k % 5) * w, (k // 5) * h))
        sheet.save(f"{out}/grid_{g // per + 1}.png")
else:
    pages = range(1, len(d) + 1) if mode == "all" else [int(p) for p in mode.split(",")]
    for p in pages:
        d[p - 1].get_pixmap(dpi=dpi).save(f"{out}/page_{p:02d}.png")
for i, pg in enumerate(d):
    t = pg.get_text().strip().split("\n")
    print(i + 1, "|", " / ".join(x for x in t[:2])[:90])
