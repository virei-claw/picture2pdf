# Notes

## Page size vs. file size

The PDF page size is `image size / dpi`. The rectified slide is 3200x1800, so:

| dpi | page size | note |
|-----|-----------|------|
| 240 | 13.33 x 7.5 in | standard 16:9 widescreen slide |
| 288 | 11.11 x 6.25 in | smaller physical page, same pixels |
| 120 | 26.67 x 15.00 in | large poster-ish page |

File size scales with `dpi` only through the pixel count (which is fixed) and
with `--quality`. A 15-page deck at 3200x1800 / q93 lands around 25 MB. To
shrink it, re-render with a smaller `--max-width` (e.g. 2400 keeps text crisp
at 180 dpi and roughly halves the size) or a lower `--quality`.

## Verifying

`verify.py <pdf>` prints the page count and page size. Add `--render <dir>` to
dump PNGs of the pages for a visual check, e.g.

```powershell
& $py "<skill>/scripts/verify.py" "out.pdf" --render "$env:TEMP\\pdfcheck" --pages 1,9
```

## When a page comes out wrong

1. Render that single photo and look at the quad:
   `warp.py --index N --src <photos> --out <dir>` -> `test_NN.png`, `debug_quad.png`.
   The red polygon in `debug_quad.png` should hug the projected screen.
2. A quad that is too tight (cropping the slide edges) or too loose (including
   the wall) usually means the photo has a dark or strongly coloured border
   around the projection.
3. If the page order is wrong, rename the source files - the order comes from
   the filenames, not from the file timestamps.
4. If the colour still looks cast, check the `clean.py` output for that slide:
   a dark slide is skipped on purpose (median luminance < 130) because
   de-casting it would wash out a dark background design.

## Why the hole fill looks the way it does

`warp.py` finds the screen by masking blue-ish bright pixels, then filling the
background pockets enclosed by the screen. The fill keeps every background
pixel that is 4-connected to the image border. When OpenCV is importable this
is done with `cv2.connectedComponents`; otherwise a pure-numpy flood fill is
used. Both give identical output - the OpenCV path is roughly 150x faster and
is what makes a 15-page run finish in about a minute.
