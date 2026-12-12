# -*- coding: utf-8 -*-
"""Build a single PDF from the de-cast rectified slides.

Usage:
  make_pdf.py <clean_dir> <out.pdf> [--dpi 240] [--quality 93] [--max-width 3200]

Page size = image size / dpi, so a 3200x1800 slide at 240 dpi becomes a
13.33 x 7.5 inch (16:9) page.
"""
import os, sys, glob
from PIL import Image


def build(clean_dir, out_pdf, dpi=240, quality=93, max_width=0):
    files = sorted(glob.glob(os.path.join(clean_dir, "slide_*.png")))
    if not files:
        raise SystemExit("no slide_*.png found in %s" % clean_dir)
    pages = []
    for f in files:
        im = Image.open(f).convert("RGB")
        if max_width and im.width > max_width:
            h = max(1, int(im.height * max_width / im.width))
            im = im.resize((max_width, h), Image.LANCZOS)
        pages.append(im)
    os.makedirs(os.path.dirname(os.path.abspath(out_pdf)) or ".", exist_ok=True)
    pages[0].save(out_pdf, "PDF", save_all=True, append_images=pages[1:],
                  resolution=float(dpi), quality=int(quality))
    w, h = pages[0].size
    print("PDF  : %s" % out_pdf)
    print("pages: %d   page: %.2f x %.2f in (%dx%d @ %d dpi)"
          % (len(pages), w / dpi, h / dpi, w, h, dpi))
    print("size : %.1f MB" % (os.path.getsize(out_pdf) / 1048576.0))
    return out_pdf


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2:
        raise SystemExit(__doc__)
    clean_dir, out_pdf = args[0], args[1]
    dpi, quality, maxw = 240, 93, 0
    i = 2
    while i < len(args):
        if args[i] == "--dpi":
            i += 1; dpi = int(args[i])
        elif args[i] == "--quality":
            i += 1; quality = int(args[i])
        elif args[i] == "--max-width":
            i += 1; maxw = int(args[i])
        i += 1
    build(clean_dir, out_pdf, dpi, quality, maxw)
