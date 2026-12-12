# -*- coding: utf-8 -*-
"""Step 1b - de-cast the rectified slides.

Projector photos carry a strong colour cast (usually blue) that the slide itself
never had. This step divides the cast out per channel, using the brightest 0.8%
of pixels as the white reference, so a white slide reads white again while
saturated artwork keeps its hue.

Also reports the residual skew of the long horizontal rules -- if it is not
~0.0 deg the quad detection in warp.py missed.
"""
import os, glob, json, sys
import numpy as np
from PIL import Image

SLIDES = os.environ.get("P2P_SLIDES", r"D:\codexProjects\_picture2pdf\slides")
CLEAN = os.environ.get("P2P_CLEAN", r"D:\codexProjects\_picture2pdf\clean")
WHITE = float(os.environ.get("P2P_WHITE", "250"))
PCT = float(os.environ.get("P2P_WPCT", "99.2"))
MAXGAIN = float(os.environ.get("P2P_MAXGAIN", "2.2"))
KNEE = 0.90


def de_cast(im):
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    if float(np.median(a.mean(axis=2))) < 130:      # genuinely dark slide -> leave alone
        return im, None
    out = np.empty_like(a)
    gains = []
    for c in range(3):
        p = float(np.percentile(a[:, :, c], PCT))
        g = min(WHITE / max(p, 1.0), MAXGAIN)
        gains.append(g)
        ch = a[:, :, c] * g
        hi = (ch - KNEE * 255) / max(255 - KNEE * 255, 1)
        ch = np.where(ch <= KNEE * 255, ch, KNEE * 255 + (255 - KNEE * 255) * (1 - np.exp(-np.clip(hi, 0, None))))
        out[:, :, c] = ch
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), gains


def skew_deg(im):
    """Residual tilt of the horizontal blue rules (0.0 = perfect rectification)."""
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    H, W = a.shape[:2]
    blue = ((a[:, :, 2] - a[:, :, 0]) > 45) & (a[:, :, 2] > 110)
    rows = blue.sum(axis=1)
    bands, st = [], None
    for y in range(H):
        if rows[y] > W * 0.55 and st is None: st = y
        elif rows[y] <= W * 0.55 and st is not None:
            bands.append((st, y)); st = None
    out = []
    for (y0, y1) in [b for b in bands if b[1] - b[0] <= 40]:
        ys, xs = np.nonzero(blue[y0:y1])
        if len(xs) < 200: continue
        A = np.vstack([xs, np.ones(len(xs))]).T
        coef, *_ = np.linalg.lstsq(A, ys.astype(float), rcond=None)
        out.append((y0, y1, float(np.degrees(np.arctan(coef[0])))))
    return out


def main():
    os.makedirs(CLEAN, exist_ok=True)
    files = sorted(glob.glob(os.path.join(SLIDES, "slide_*.png")))
    if not files:
        print("no slides in", SLIDES); return
    report = []
    for f in files:
        im = Image.open(f).convert("RGB")
        d, gains = de_cast(im)
        sk = skew_deg(d)
        out = os.path.join(CLEAN, os.path.basename(f))
        d.save(out)
        tilt = max([abs(s[2]) for s in sk], default=0.0)
        report.append({"file": os.path.basename(f), "gains": gains, "skew_deg": tilt,
                       "rules": [[int(s[0]), int(s[1])] for s in sk]})
        flag = "  <-- CHECK" if tilt > 0.35 else ""
        print("%s  gains=%s  tilt=%.3f deg%s" % (
            os.path.basename(f),
            "None" if gains is None else "(%.2f %.2f %.2f)" % tuple(gains), tilt, flag))
    json.dump(report, open(os.path.join(CLEAN, "decast_report.json"), "w"), indent=1)
    print("cleaned ->", CLEAN)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        SLIDES, CLEAN = sys.argv[1], sys.argv[2]
    main()
