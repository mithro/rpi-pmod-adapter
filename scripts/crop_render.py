#!/usr/bin/env python3
"""Crop a render to what it shows.

    uv run --no-project --with pillow python -I scripts/crop_render.py images/a.png ... [--fill images/b.png ...]

kicad-cli draws the board in the middle of a frame of a fixed size, so
a render has wide empty margins.  Each image here was rendered on a
transparent background: it is cut to the box of what is not transparent
plus MARGIN pixels, laid on the flat BACKGROUND and written back.  An
image whose drawing reaches the frame is refused, as part of it is cut
off, unless it is named after --fill: a close-up meant to fill its
frame, which is only laid on the background.
"""
import sys

from PIL import Image

MARGIN = 24
#: A flat light grey-blue: the white Arty and the dark boards both stand
#: out on it, in GitHub's light and dark themes alike.
BACKGROUND = (200, 202, 218)


def crop(path: str, fill: bool = False) -> None:
    im = Image.open(path).convert("RGBA")
    box = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if box is None:
        sys.exit(f"{path}: nothing drawn")
    if fill:
        out = Image.new("RGB", im.size, BACKGROUND)
        out.paste(im, (0, 0), im)
        out.save(path, optimize=True)
        print(f"{path}: {out.width} x {out.height}, fills its frame")
        return
    if box == (0, 0, *im.size):
        sys.exit(f"{path}: the drawing fills the frame (rendered without a transparent background, or cut off)")
    for lo, hi, size in ((box[0], box[2], im.width), (box[1], box[3], im.height)):
        if lo == 0 or hi == size:
            sys.exit(f"{path}: the drawing touches the frame's edge, so part of it is cut off")
    im = im.crop(box)
    out = Image.new("RGB", (im.width + 2 * MARGIN, im.height + 2 * MARGIN), BACKGROUND)
    out.paste(im, (MARGIN, MARGIN), im)
    out.save(path, optimize=True)
    print(f"{path}: {out.width} x {out.height}")


if __name__ == "__main__":
    names = sys.argv[1:]
    split = names.index("--fill") if "--fill" in names else len(names)
    for name in names[:split]:
        crop(name)
    for name in names[split + 1:]:
        crop(name, fill=True)
