---
name: picture2pdf
description: Turn photos of a projected slide deck into one 16:9 PDF - detects the projected screen quad in each photo, rectifies it to a flat 3200x1800 slide, removes the projector's colour cast, and assembles the pages in filename order. Use when the user has phone photos of slides/a projected screen and wants a PDF, a printable handout, or straightened pages. Not for rebuilding an editable PPTX - use picture2ppt2pdf for that.
---

# picture2pdf

Photos of a projected screen are distorted (trapezoid, projector colour cast) and
shot at an angle. This skill straightens them into flat slide images and packs
them into a single PDF, one page per photo.

```
photos -> rectify (perspective) -> slides/slide_NN.png   (3200x1800)
       -> de-cast (projector colour cast removed) -> clean/slide_NN.png
       -> assemble -> out.pdf   (16:9, page size = image size / dpi)
```

The result is an **image-based** PDF: pages are pixel-perfect reproductions of
what was projected, but the text is not selectable. If the user needs editable
slides, use the `picture2ppt2pdf` skill instead.

## Run it

One command (does rectify -> de-cast -> PDF, then deletes its scratch dir):

```powershell
powershell -ExecutionPolicy Bypass -File "<skill>/scripts/run.ps1" -Src "<folder of photos>" -Out "<out.pdf>"
```

Useful switches: `-Dpi 240` (page size; 240 dpi on a 3200x1800 slide = 13.33 x 7.5 in),
`-Quality 93` (JPEG quality inside the PDF, 1-100), `-Work <dir>` (keep the
intermediate slides in a known folder), `-KeepWork` (keep them).

Run the three stages by hand when you need to inspect or retry one of them:

```powershell
$py = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
$s  = "<skill>/scripts"
& $py "$s\warp.py"     --all --src "<photos>" --out "<work>\\slides"
& $py "$s\clean.py"    "<work>\\slides" "<work>\\clean"
& $py "$s\make_pdf.py" "<work>\\clean" "<out.pdf>" --dpi 240 --quality 93
& $py "$s\verify.py"   "<out.pdf>"
```

`warp.py --index N` rectifies a single photo and writes `test_NN.png` plus
`debug_quad.png` - use it to debug a page that comes out wrong.

## Rules that matter

- **Filename order is page order.** Pages are sorted by filename, so name the
  photos so that alphabetical order equals slide order (`01_...jpg`, `02_...jpg`).
- **Always de-cast before packaging.** A raw rectified photo keeps the
  projector's blue cast; `clean.py` divides it out per channel using the
  brightest 0.8% of pixels as the white reference. Genuinely dark slides are
  detected (median luminance < 130) and left alone.
- **Read the tilt number.** `clean.py` prints the residual tilt of the long
  horizontal rules. It must be ~0.0 deg. A non-zero value means the quad
  detection missed and that page is slightly trapezoidal - re-run that photo
  with `warp.py --index N` and check `debug_quad.png`.
- **Check `manifest.json`** in the slides folder. Pages whose status is
  `fallback` had no detectable screen quad: the photo was fitted onto a white
  16:9 canvas instead of being rectified, so that page is not straightened.
- **Do not edit the source photos.** Everything happens in the scratch dir.
- **Delete the scratch dir when done** (`run.ps1` does it unless `-KeepWork`).

See `references/NOTES.md` for page-count, file-size and verification notes.
