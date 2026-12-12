# -*- coding: utf-8 -*-
"""Verify a generated PDF: page count, page size, and optional page renders.

Usage: verify.py <pdf> [--render <dir>] [--pages 1,2]
"""
import os, sys


def verify(pdf, render_dir=None, pages=None):
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError:
            print("pymupdf not installed - skipping PDF verification")
            return False
    d = pymupdf.open(pdf)
    r = d[0].rect
    print("file   : %s" % pdf)
    print("pages  : %d" % d.page_count)
    print("page   : %.2f x %.2f in  (%.2f:%.2f)"
          % (r.width / 72, r.height / 72, r.width / r.height, 1))
    print("size   : %.1f MB" % (os.path.getsize(pdf) / 1048576.0))
    if render_dir:
        os.makedirs(render_dir, exist_ok=True)
        want = pages or range(1, d.page_count + 1)
        for i in want:
            pm = d[i - 1].get_pixmap(dpi=96)
            pm.save(os.path.join(render_dir, "page_%02d.png" % i))
        print("rendered %d page(s) -> %s" % (len(list(want)), render_dir))
    d.close()
    return True


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        raise SystemExit(__doc__)
    rd, pgs = None, None
    i = 1
    while i < len(a):
        if a[i] == "--render":
            i += 1; rd = a[i]
        elif a[i] == "--pages":
            i += 1; pgs = [int(x) for x in a[i].split(",")]
        i += 1
    verify(a[0], rd, pgs)
