# -*- coding: utf-8 -*-
"""Detect the projected screen quad and rectify it to a flat 3200x1800 slide.

Quad detection + perspective correction.  numpy + PIL only; OpenCV is used
opportunistically for the hole-fill step when available (results are identical,
it is ~150x faster than the pure-numpy flood fill).
"""
import os, glob, json, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw

SRC = os.environ.get("P2P_SRC", os.getcwd())
OUT = os.environ.get("P2P_SLIDES", os.path.join(tempfile.gettempdir(), "picture2pdf", "slides"))
DET_W = 1400


def screen_mask(a, loose=False):
    R = a[:, :, 0].astype(np.int16); G = a[:, :, 1].astype(np.int16); B = a[:, :, 2].astype(np.int16)
    gray = 0.299 * R + 0.587 * G + 0.114 * B
    if loose:
        return (B - R > 30) & (gray > 35)
    return (B - R > 42) & (gray > 85)


def fill_holes(m):
    """Fill background pockets that are enclosed by the screen region.

    Semantics: keep every background pixel that is 4-connected to the image
    border; everything else (the screen plus its interior pockets) is filled.
    """
    try:
        import cv2
    except Exception:
        return _fill_holes_numpy(m)
    n, lab = cv2.connectedComponents((~m).astype(np.uint8), connectivity=4)
    border = np.unique(np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]]))
    border = border[border != 0]
    return ~np.isin(lab, border)


def _fill_holes_numpy(m):
    h, w = m.shape
    bg = ~m
    reach = np.zeros_like(bg)
    reach[0, :] |= bg[0, :]; reach[-1, :] |= bg[-1, :]
    reach[:, 0] |= bg[:, 0]; reach[:, -1] |= bg[:, -1]
    for _ in range(1500):
        nxt = reach.copy()
        nxt[1:, :] |= reach[:-1, :]; nxt[:-1, :] |= reach[1:, :]
        nxt[:, 1:] |= reach[:, :-1]; nxt[:, :-1] |= reach[:, 1:]
        nxt &= bg
        if nxt.sum() == reach.sum():
            break
        reach = nxt
    return ~reach


def label_components(m):
    h, w = m.shape
    labels = np.zeros((h, w), np.int32)
    parent = [0]
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb: parent[rb] = ra
            else: parent[ra] = rb
    nxt = 1
    prev_runs = []
    for y in range(h):
        idx = np.flatnonzero(m[y])
        if len(idx) == 0:
            prev_runs = []
            continue
        runs = []
        s = p = idx[0]
        for v in idx[1:]:
            if v != p + 1:
                runs.append((s, p)); s = v
            p = v
        runs.append((s, p))
        cur = []
        for (s, e) in runs:
            lbl = None
            for (ps, pe, pl) in prev_runs:
                if ps <= e and s <= pe:
                    if lbl is None:
                        lbl = pl
                    else:
                        union(lbl, pl)
            if lbl is None:
                lbl = nxt; parent.append(nxt); nxt += 1
            labels[y, s:e + 1] = lbl
            cur.append((s, e, lbl))
        prev_runs = cur
    flat = labels.ravel()
    if flat.max() == 0:
        return labels, {}
    lut = np.zeros(nxt, np.int32)
    for v in range(1, nxt):
        lut[v] = find(v)
    flat = lut[flat]
    labels = flat.reshape(h, w)
    ids, cnt = np.unique(labels[labels > 0], return_counts=True)
    return labels, dict(zip(ids.tolist(), cnt.tolist()))


def robust_line(pts):
    x = pts[:, 0].astype(float); y = pts[:, 1].astype(float)
    keep = np.ones(len(x), bool); coef = np.array([0.0, 0.0])
    for _ in range(15):
        if keep.sum() < 12: break
        A = np.vstack([x[keep], np.ones(keep.sum())]).T
        coef, *_ = np.linalg.lstsq(A, y[keep], rcond=None)
        res = np.abs(y - (coef[0] * x + coef[1]))
        s = np.median(res[keep]) * 1.4826 + 1e-6
        newk = res < max(2.5 * s, 1.5)
        if newk.sum() < 12 or (newk == keep).all(): break
        keep = newk
    return float(coef[0]), float(coef[1])


def edge_lines(comp):
    """Fit the four boundary lines of the selected screen component."""
    cols = np.flatnonzero(comp.any(axis=0))
    top_pts = []; bot_pts = []
    for x in cols:
        ys = np.flatnonzero(comp[:, x])
        top_pts.append((x, ys.min())); bot_pts.append((x, ys.max()))
    rows = np.flatnonzero(comp.any(axis=1))
    left_pts = []; right_pts = []
    for y in rows:
        xs = np.flatnonzero(comp[y])
        left_pts.append((y, xs.min())); right_pts.append((y, xs.max()))
    at, bt = robust_line(np.array(top_pts, float))
    ab, bb = robust_line(np.array(bot_pts, float))
    al, bl = robust_line(np.array(left_pts, float))
    ar, br = robust_line(np.array(right_pts, float))
    return (at, bt), (ab, bb), (al, bl), (ar, br)


def intersect(a1, b1, a2, b2):
    den = 1 - a1 * a2
    if abs(den) < 1e-9: return None
    y = (a1 * b2 + b1) / den
    return (a2 * y + b2, y)


def corners_from_lines(at, bt, ab, bb, al, bl, ar, br):
    pts = [intersect(at, bt, al, bl), intersect(at, bt, ar, br),
           intersect(ab, bb, ar, br), intersect(ab, bb, al, bl)]
    if any(p is None for p in pts): return None
    return np.array(pts, float)


def snap_bezel(lum, a, b, axis, span=30):
    """Move a fitted edge line onto the dark bezel that frames the projection."""
    h, w = lum.shape
    best, bestoff = 1e18, 0
    n = 160
    for off in range(-span, span + 1):
        vals = []
        for k in range(n):
            t = (k + 0.5) / n
            if axis == 0:
                x = int(t * (w - 1)); y = int(round(a * x + b)) + off
                if y < 1 or y >= h - 1: continue
                vals.append(lum[y, x])
            else:
                y = int(t * (h - 1)); x = int(round(a * y + b)) + off
                if x < 1 or x >= w - 1: continue
                vals.append(lum[y, x])
        if len(vals) < n * 0.6: continue
        v = float(np.mean(vals))
        if v < best:
            best, bestoff = v, off
    return b + bestoff, best


def homography(src, dst):
    A = []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    A = np.array(A, float)
    _, _, vt = np.linalg.svd(A)
    H = vt[-1].reshape(3, 3)
    return H / H[2, 2]


def rectify(img, quad, out_w, out_h):
    dst = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], float)
    H = homography(dst, quad)
    coeffs = [H[0, 0], H[0, 1], H[0, 2], H[1, 0], H[1, 1], H[1, 2], H[2, 0], H[2, 1], H[2, 2]]
    return img.transform((out_w, out_h), Image.PERSPECTIVE, coeffs, Image.BICUBIC)


def detect(path, out_w=3200, out_h=1800, debug=False):
    im = Image.open(path).convert("RGB")
    W0, H0 = im.size
    scale = DET_W / W0
    small = im.resize((DET_W, int(round(H0 * scale))), Image.BILINEAR)
    a = np.asarray(small).astype(np.int16)
    def build(loose):
        mm = screen_mask(a, loose)
        fl = fill_holes(mm)
        lb, sz = label_components(fl)
        if not sz:
            return None
        bst = max(sz.items(), key=lambda kv: kv[1])[0]
        cc = lb == bst
        lines = edge_lines(cc)
        q0 = corners_from_lines(lines[0][0], lines[0][1], lines[1][0], lines[1][1], lines[2][0], lines[2][1], lines[3][0], lines[3][1])
        return cc, lines, q0
    got = build(False)
    if got is None:
        return None, None
    comp, ((at, bt), (ab, bb), (al, bl), (ar, br)), q = got
    # a dark-blue slide graphic may have been dropped by the tight mask; detect and retry
    if q is not None:
        probe = []
        for yy in range(0, a.shape[0], 7):
            xx = int(round(al * yy + bl))
            for dx in range(4, 40):
                if 0 <= xx - dx < a.shape[1]:
                    probe.append(a[yy, xx - dx])
        if len(probe) > 50:
            pr = np.asarray(probe, np.int16)
            frac = float(((pr[:, 2] - pr[:, 0]) > 90).mean())
            if frac > 0.45:
                got2 = build(True)
                if got2 is not None:
                    comp, ((at, bt), (ab, bb), (al, bl), (ar, br)), q = got2
    lum = 0.299 * a[:, :, 0].astype(np.float64) + 0.587 * a[:, :, 1].astype(np.float64) + 0.114 * a[:, :, 2].astype(np.float64)
    med = float(np.median(lum))
    q = corners_from_lines(at, bt, ab, bb, al, bl, ar, br)
    if q is None:
        return None, None
    def black_ratio(quad):
        r = rectify(im, quad / scale, 400, 225)
        aa = np.asarray(r.convert("RGB"))
        return float((aa.max(axis=2) < 12).mean())
    base_black = black_ratio(q)
    at0, bt0, ab0, bb0, al0, bl0, ar0, br0 = at, bt, ab, bb, al, bl, ar, br
    # --- snap each edge onto the dark bezel (only if a clearly darker line exists) ---
    for _ in range(3):
        moved = False
        for (aa, bb2, axis) in ((at, bt, 0), (ab, bb, 0), (al, bl, 1), (ar, br, 1)):
            nb, val = snap_bezel(lum, aa, bb2, axis)
            if val < 0.62 * med:
                if axis == 0:
                    if aa == at: bt = nb
                    else: bb = nb
                else:
                    if aa == al: bl = nb
                    else: br = nb
                moved = True
        q = corners_from_lines(at, bt, ab, bb, al, bl, ar, br)
        if q is None or not moved:
            break
        if black_ratio(q) > base_black + 0.05:
            q = corners_from_lines(at0, bt0, ab0, bb0, al0, bl0, ar0, br0)
            break
    q_full = q / scale
    if debug:
        vis = im.copy().resize((DET_W, int(round(H0 * scale))))
        d = ImageDraw.Draw(vis)
        d.polygon([tuple(p) for p in q_full / scale], outline=(255, 0, 0), width=5)
        vis.save(os.path.join(OUT, "debug_quad.png"))
    return rectify(im, q_full, out_w, out_h), q_full


def _photos():
    """All source photos, sorted by filename -> filename order IS the slide order."""
    fs = []
    for pat in ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG"):
        fs += glob.glob(os.path.join(SRC, pat))
    return sorted(set(fs), key=lambda p: os.path.basename(p).lower())


def _fallback(im, out_w, out_h):
    """No quad found: fit the photo onto a white 16:9 canvas so the page count holds."""
    canvas = Image.new("RGB", (out_w, out_h), (255, 255, 255))
    sc = min(out_w / im.width, out_h / im.height)
    nw, nh = max(1, int(im.width * sc)), max(1, int(im.height * sc))
    canvas.paste(im.resize((nw, nh), Image.LANCZOS), ((out_w - nw) // 2, (out_h - nh) // 2))
    return canvas


def _photos(src):
    """All source photos, sorted by filename -> filename order IS the slide order."""
    fs = []
    for pat in ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG"):
        fs += glob.glob(os.path.join(src, pat))
    return sorted(set(fs), key=lambda p: os.path.basename(p).lower())


def _parse(argv):
    o = {"mode": None, "src": SRC, "out": OUT, "index": 0,
         "w": int(os.environ.get("P2P_W", "3200")), "h": int(os.environ.get("P2P_H", "1800"))}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--all", "all"):
            o["mode"] = "all"
        elif a in ("--index", "-i"):
            i += 1; o["mode"] = "index"; o["index"] = int(argv[i])
        elif a == "--src":
            i += 1; o["src"] = argv[i]
        elif a == "--out":
            i += 1; o["out"] = argv[i]
        elif a == "--size":
            i += 1; wh = argv[i].lower().split("x"); o["w"] = int(wh[0]); o["h"] = int(wh[1])
        i += 1
    return o


if __name__ == "__main__":
    o = _parse(sys.argv[1:])
    os.makedirs(o["out"], exist_ok=True)
    files = _photos(o["src"])
    if not files:
        print("no photos found in", o["src"]); sys.exit(1)
    W, H = o["w"], o["h"]
    if o["mode"] == "all":
        manifest, ok, fb = [], 0, 0
        for i, f in enumerate(files):
            name = os.path.join(o["out"], "slide_%02d.png" % (i + 1))
            entry = {"page": i + 1, "src": os.path.basename(f)}
            if os.path.exists(name):          # resume: skip what is already done
                entry["status"] = "cached"
                manifest.append(entry); ok += 1
                print("[skip] %s" % os.path.basename(name)); continue
            try:
                out, q = detect(f, W, H, debug=False)
            except Exception as e:
                out, q = None, None
                print("[ERR] %s -> %s: %s" % (os.path.basename(f), type(e).__name__, e))
            if out is None:
                out = _fallback(Image.open(f).convert("RGB"), W, H)
                entry["status"] = "fallback"
                fb += 1
                print("[WARN] %s -> no screen quad found, page fitted as-is" % os.path.basename(f))
            else:
                entry["status"] = "ok"; ok += 1
            out.save(name)
            entry["quad"] = None if q is None else np.round(q, 1).tolist()
            manifest.append(entry)
            print("[ok] %s -> %s" % (os.path.basename(f), os.path.basename(name)))
        json.dump(manifest, open(os.path.join(o["out"], "manifest.json"), "w"), indent=1)
        print("rectified: %d ok, %d fitted-as-is, %d total" % (ok, fb, len(files)))
    else:
        i = o["index"]
        out, q = detect(files[i], W, H, debug=True)
        print("quad:", None if q is None else np.round(q, 1).tolist())
        if out is not None:
            out.save(os.path.join(o["out"], "test_%02d.png" % (i + 1)))
            print("saved", out.size)
