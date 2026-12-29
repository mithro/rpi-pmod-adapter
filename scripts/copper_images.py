#!/usr/bin/env python3
"""Finish the copper plots kicad-cli exported: images/copper-*.svg.

    scripts/kicad10.sh copper-images     (exports the three, then runs this)

Each plot loses kicad-cli's title, which holds the time it was made,
and gets the renders' background with their margin round a white
board, so a plot and a render at one width show the board at one size.
All three have the plug edge up, as the renders do.

* copper-top: the front copper and silk, turned half a turn so the plug
  edge is up, the way the front silk reads.
* copper-bottom: the back copper and silk, mirrored by kicad-cli and
  turned: the board as seen from the back.
* copper-both: both layers seen from the back (mirrored by kicad-cli),
  the back over the front, turned like copper-bottom, with a ring round each of the socket's power
  pins: RINGS gives the colours.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import pinmap

ROOT = Path(__file__).resolve().parent.parent
BOARD = (65.65, 29.5)
#: The socket's pin 1 in the tab frame (x' along the header, y' up from
#: the plug edge), its rows and its pitch.
PIN1, ROWS, PITCH = (57.32, 26.99), (26.99, 24.45), 2.54
RINGS = (("GND", pinmap.HEADER_GND, "#1a8f1a"), ("3V3", pinmap.HEADER_3V3, "#e08a00"), ("5V", pinmap.HEADER_5V, "#8a2be2"))
RING_R, RING_W = 1.2, 0.3
#: The renders' background (crop_render.BACKGROUND) and their margin:
#: 24 px where the board is 1399 px wide (pcb-top.png, pcb-bottom.png).
BACKGROUND, MARGIN, CORNER = "#c8cada", 24 * 65.65 / 1399, 1.5


def finish(name: str, turned: bool, rings: bool) -> None:
    path = ROOT / "images" / f"copper-{name}.svg"
    text = path.read_text()
    text = re.sub(r"<title>.*?</title>\s*", "", text, flags=re.S)
    w, h = (float(v) for v in re.search(r'viewBox="0\.0000 0\.0000 ([\d.]+) ([\d.]+)"', text).groups())
    head = text.index(">", text.index("<svg")) + 1
    tail = text.rindex("</svg>")
    extra = ""
    if rings:
        # The plot is cut to the outline's own box, a hair inside the board's.
        ox, oy = (BOARD[0] - w) / 2, (BOARD[1] - h) / 2
        for _, pins, colour in RINGS:
            for pin in pins:
                x = PIN1[0] - PITCH * ((pin - 1) // 2) - ox
                x = w - x       # the plot is mirrored
                y = BOARD[1] - ROWS[(pin - 1) % 2] - oy
                extra += (f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{RING_R}" fill="none" '
                          f'stroke="{colour}" stroke-width="{RING_W}"/>\n')
    turn = f' transform="rotate(180 {w / 2:.4f} {h / 2:.4f})"' if turned else ""
    m = MARGIN
    size = f'width="{w + 2 * m:.4f}mm" height="{h + 2 * m:.4f}mm" viewBox="{-m:.4f} {-m:.4f} {w + 2 * m:.4f} {h + 2 * m:.4f}"'
    svg, n = re.subn(r'width="[\d.]+mm" height="[\d.]+mm" viewBox="[^"]*"', size, text[:head])
    assert n == 1, f"{path}: no size on its svg element"
    path.write_text(svg + f'\n<rect x="{-m:.4f}" y="{-m:.4f}" width="{w + 2 * m:.4f}" height="{h + 2 * m:.4f}" fill="{BACKGROUND}"/>\n'
                    f'<rect width="{w}" height="{h}" rx="{CORNER}" fill="#ffffff"/>\n<g{turn}>\n'
                    + text[head:tail] + extra + "</g>\n</svg>\n")
    print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    finish("top", turned=True, rings=False)
    finish("bottom", turned=True, rings=False)
    finish("both", turned=True, rings=True)
