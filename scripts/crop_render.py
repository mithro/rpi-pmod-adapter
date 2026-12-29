#!/usr/bin/env python3
"""Finish a render: cut away the empty frame, smooth the edges.

    uv run --no-project --with pillow python -I scripts/crop_render.py \\
        images/a.png ... [--box X0,Y0,X1,Y1 images/b.png] [--fill images/c.png]

kicad-cli draws the board in the middle of a frame of a fixed size, on a
transparent background, with hard edges and with the shadows it would
cast on a floor left as faint smudges round the boards.  Each image is
rendered SCALE times the size it is wanted at, and here it is:

* cleaned: only what is fully opaque is kept, which drops the smudges;
* cut to the box of what is left plus MARGIN pixels.  An image whose
  drawing reaches the frame is refused, as part of it is cut off;
* laid on the flat BACKGROUND;
* made SCALE times smaller, which smooths every edge.

An image after --box is cut to that box of the frame (in the render's
own pixels) and not to its drawing, which must lie inside it: two
renders made with one zoom and pivot and cut to one box show what they
share at one size and in one place.  An image after --fill is a
close-up meant to fill its frame: it is not cut.
"""
import sys

from PIL import Image

#: Each render is made this many times the size it is kept at.
SCALE = 2
MARGIN = 24 * SCALE
#: A flat light grey-blue: the white Arty and the dark boards both stand
#: out on it, in GitHub's light and dark themes alike.
BACKGROUND = (200, 202, 218)
#: The boards are fully opaque; a shadow on the floor that is not there
#: is at most four fifths so.
OPAQUE = 250


def finish(path: str, box: tuple[int, int, int, int] | None = None, fill: bool = False) -> None:
    im = Image.open(path).convert("RGBA")
    im.putalpha(im.getchannel("A").point(lambda a: 255 if a >= OPAQUE else 0))
    drawn = im.getbbox()
    if drawn is None:
        sys.exit(f"{path}: nothing drawn")
    if fill:
        box = (0, 0, *im.size)
    elif box is None:
        if drawn[0] == 0 or drawn[1] == 0 or drawn[2] == im.width or drawn[3] == im.height:
            sys.exit(f"{path}: the drawing touches the frame's edge, so part of it is cut off")
        box = (max(0, drawn[0] - MARGIN), max(0, drawn[1] - MARGIN),
               min(im.width, drawn[2] + MARGIN), min(im.height, drawn[3] + MARGIN))
    elif not (box[0] < drawn[0] and box[1] < drawn[1] and drawn[2] < box[2] and drawn[3] < box[3]
              and box[2] <= im.width and box[3] <= im.height):
        sys.exit(f"{path}: the drawing is {drawn} in a frame of {im.size}, not inside the box {box}")
    im = im.crop(box)
    out = Image.new("RGB", im.size, BACKGROUND)
    out.paste(im, (0, 0), im)
    out = out.resize((out.width // SCALE, out.height // SCALE), Image.LANCZOS)
    out.save(path, optimize=True)
    print(f"{path}: drawn {drawn}, cut to {box}, kept at {out.width} x {out.height}")


def main() -> None:
    args = sys.argv[1:]
    while args:
        arg = args.pop(0)
        if arg == "--fill":
            finish(args.pop(0), fill=True)
        elif arg == "--box":
            x0, y0, x1, y1 = (int(v) for v in args.pop(0).split(","))
            finish(args.pop(0), box=(x0, y0, x1, y1))
        else:
            finish(arg)


if __name__ == "__main__":
    main()
