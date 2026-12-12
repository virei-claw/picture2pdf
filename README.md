# picture2pdf

Turn phone photos of a projected slide deck into a single, straightened 16:9 PDF.

A Codex / Claude Code **skill**: point it at a folder of photos and it detects the
projected screen in each one, rectifies it to a flat 3200x1800 slide, removes the
projector's colour cast, and packs the pages into one PDF in filename order.

## What it does

| stage | what happens |
|-------|--------------|
| rectify | finds the projected screen quad, applies a perspective warp to a flat 3200x1800 slide |
| de-cast | divides out the projector's colour cast, using the brightest 0.8% of pixels as the white reference (genuinely dark slides are left alone) |
| assemble | writes one 16:9 PDF, page size = image size / dpi |

The result is an **image-based** PDF: pages are pixel-perfect reproductions of what
was projected, but the text is not selectable. For editable slides use
`picture2ppt2pdf` instead.

## Requirements

- Python 3.10+ with `numpy`, `pillow`, `opencv-python`, `pymupdf`
- PowerShell (for the `run.ps1` wrapper)

`opencv-python` is optional but recommended: it only speeds up the hole-fill step
(~150x) and produces identical output to the pure-numpy fallback.

## Install

Copy this folder into your agent's skills directory:

```
~/.agents/skills/picture2pdf/
```

## Usage

One command (rectify -> de-cast -> PDF, then deletes its scratch dir):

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
& $py "$s\warp.py"     --all --src "<photos>" --out "<work>\slides"
& $py "$s\clean.py"    "<work>\slides" "<work>\clean"
& $py "$s\make_pdf.py" "<work>\clean" "<out.pdf>" --dpi 240 --quality 93
& $py "$s\verify.py"   "<out.pdf>"
```

`warp.py --index N` rectifies a single photo and writes `test_NN.png` plus
`debug_quad.png` - use it to debug a page that comes out wrong.

## Tips that matter

- **Filename order is page order.** Name the photos so that alphabetical order
  equals slide order (`01_...jpg`, `02_...jpg`).
- **Read the tilt number.** `clean.py` prints the residual tilt of the long
  horizontal rules. It must be ~0.0 deg. A non-zero value means the quad
  detection missed and that page is slightly trapezoidal - re-run that photo
  with `warp.py --index N` and check `debug_quad.png`.
- **Check `manifest.json`** in the slides folder. Pages whose status is
  `fallback` had no detectable screen quad, so that page is not straightened.
- **Do not edit the source photos.** Everything happens in the scratch dir.

See [references/NOTES.md](references/NOTES.md) for page-count, file-size and
verification notes.

## Layout

```
SKILL.md              skill entry point (the agent-facing instructions)
agents/openai.yaml   UI metadata for the skill picker
references/NOTES.md   page size / file size / verification notes
scripts/run.ps1       one-shot wrapper: rectify -> de-cast -> PDF
scripts/warp.py       quad detection + perspective rectification
scripts/clean.py      projector colour-cast removal
scripts/make_pdf.py   PDF assembly
scripts/verify.py     page count / size check
```