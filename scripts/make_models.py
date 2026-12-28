#!/usr/bin/env python3
"""Simplified Raspberry Pi 4B and Digilent Arty A7, as STEP, placed around the adapter.

For the assembly renders: not the boards' real shapes, but their outlines,
holes and the parts that matter mechanically, as plain boxes, in the
adapter's own frame (the tab frame, x' along the header, y' up from the
plug edge, z up from the adapter's top face) so KiCad can draw them with
the board.  The numbers are the mechanical repository's, read off the
makers' drawings:

* Pi 4B: 85 x 56, R3, holes 2.7 at (3.5, 3.5) and 58 x 49 apart, the
  40-pin header at x 7.1-57.9, y 50-55 with pin 1 at (8.37, 51.27),
  Ethernet 13.5 tall and the two USB stacks 15.6 tall at the far end,
  the 3B+/4B PoE header 8.5 tall beside pin 40.  The adapter's socket
  (8.5) stands on the header's body (2.54), so the adapter's underside is
  11.04 above the Pi, pin 1 on pin 1, the Pi's x running against x'.
* Arty A7: 109 x 87 with no holes, on 8.7 mm rubber feet 5 from each
  corner, Pmod hosts JA-JD along the top edge on a 22.8 pitch, body
  15.24 x 13.56 standing on 3.3 legs, 5.0 tall, their rows 4.53 and 7.07
  above the Arty.  The adapter's plugs go into JB, JC and JD, pins 7.23
  and 9.77 above the Pi, which puts the Arty's top face 2.70 above the
  Pi's; the plug bodies stop 0.25 short of the host faces.

Run: uv run --no-project --with cadquery python -I scripts/make_models.py
Writes tmp/models/rpi4b and tmp/models/arty-a7, each as .step and as
.wrl.  The renders use the VRML: it carries a material for each part,
so the metal shells of the connectors shine, which a STEP colour cannot say.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cadquery as cq

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tmp/models"

PCB_GREEN = cq.Color(0.05, 0.35, 0.15)
#: The Arty A7's solder mask is white, its silk black; its sockets,
#: switches, power jack and chips are black, the Ethernet jack bare metal.
ARTY_WHITE = cq.Color(0.93, 0.93, 0.91)
BLACK = cq.Color(0.08, 0.08, 0.08)
SILVER = cq.Color(0.62, 0.62, 0.64)
GOLD = cq.Color(0.85, 0.70, 0.25)
GREY = cq.Color(0.30, 0.30, 0.32)
RUBBER = cq.Color(0.15, 0.15, 0.15)
#: How each colour's surface takes the light in the VRML: (specular,
#: shininess), both 0 to 1.  The connectors' metal shells and the pins
#: are polished; everything else is the dull DULL.
DULL = (0.10, 0.10)
SHINE = {SILVER.toTuple()[:3]: (0.95, 0.95), GOLD.toTuple()[:3]: (0.90, 0.85)}

#: The adapter's underside above the Pi's top face: header body 2.54 and
#: the socket's 8.5.  Its top face is the frame's z = 0.
ADAPTER_UNDER = 11.04
ADAPTER_THICK = 1.6
PI_TOP_Z = -(ADAPTER_UNDER + ADAPTER_THICK)
#: The Pi's frame to the adapter's: x' = 65.69 - x, y' = 78.26 - y (pin 1
#: at (8.37, 51.27) lands on the socket's pin 1 at (57.32, 26.99)).
PI_ROT_ORIGIN = (65.69, 78.26)
PI_THICK = 1.41
#: The Arty's top face above the Pi's, from the host rows (4.53, 7.07)
#: meeting the plug rows (7.23, 9.77).
ARTY_ABOVE_PI = 2.70
ARTY_TOP_Z = PI_TOP_Z + ARTY_ABOVE_PI
ARTY_THICK = 1.6
HOST_PITCH = 22.8
HOST_CENTRES = (20.2, 43.0, 65.8, 88.6)
#: The Arty's frame to the adapter's: JC (centre x 65.8) on J3 (centre x'
#: 30.65), so the plugs are in JB, JC and JD and the Pi lies within the
#: Arty's width; the top edge, y 87, at y' -2.7, so the host faces at
#: y 86.88 sit 0.25 from the plug bodies, whose faces are at y' -2.57.
ARTY_SHIFT = (30.65 - HOST_CENTRES[2], -2.7 - 87.0)
HOST_BODY = (15.24, 73.32, 86.88, 3.3, 5.0)  # width, y0, y1, legs, height
ARTY_FEET = ((5.0, 5.0), (5.0, 82.0), (104.0, 5.0), (104.0, 82.0))
ARTY_FEET_DIA, ARTY_FEET_TALL = 8.7, 3.7


def box(x0, y0, x1, y1, z0, z1):
    return (cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False)
            .translate((x0, y0, z0)))


def pi4b() -> cq.Assembly:
    a = cq.Assembly(name="rpi4b")
    slab = (cq.Workplane("XY").box(85, 56, PI_THICK, centered=False).edges("|Z").fillet(3.0)
            .translate((0, 0, -PI_THICK)))
    for x, y in ((3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)):
        slab = slab.cut(cq.Workplane("XY").circle(1.35).extrude(10).translate((x, y, -5)))
    a.add(slab, name="pcb", color=PCB_GREEN)
    a.add(box(7.1, 50.0, 57.9, 55.08, 0, 2.54), name="gpio-body", color=BLACK)
    for i in range(20):
        for row in (51.27, 53.81):
            x = 8.37 + 2.54 * i
            a.add(box(x - 0.32, row - 0.32, x + 0.32, row + 0.32, 0, 8.5), name=f"pin-{i}-{row}", color=GOLD)
    a.add(box(58.25 - 2.54, 49.86 - 2.54, 58.25 + 2.54, 49.86 + 2.54, 0, 2.54), name="poe-body", color=BLACK)
    for dx in (-1.27, 1.27):
        for dy in (-1.27, 1.27):
            a.add(box(58.25 + dx - 0.32, 49.86 + dy - 0.32, 58.25 + dx + 0.32, 49.86 + dy + 0.32, 0, 8.5),
                  name=f"poe-pin{dx}{dy}", color=GOLD)
    a.add(box(66.65, 37.995, 88.0, 53.505, 0, 13.5), name="ethernet", color=SILVER)
    a.add(box(70.5, 20.43, 88.0, 34.25, 0, 15.6), name="usb3", color=SILVER)
    a.add(box(70.3, 1.65, 88.0, 15.57, 0, 15.6), name="usb2", color=SILVER)
    a.add(box(6.875, -1.25, 15.525, 6.15, 0, 3.2), name="usb-c", color=SILVER)
    a.add(box(22.75, -1.5, 29.25, 6.0, 0, 3.0), name="hdmi0", color=SILVER)
    a.add(box(36.25, -1.5, 42.75, 6.0, 0, 3.0), name="hdmi1", color=SILVER)
    a.add(box(50.0, -2.5, 57.0, 5.0, 0, 6.0), name="audio", color=BLACK)
    a.add(box(23.0, 22.0, 38.0, 37.0, 0, 2.4), name="soc", color=GREY)
    a.add(box(43.0, 23.0, 54.0, 35.0, 0, 1.2), name="ram", color=GREY)
    return a


def arty_a7() -> cq.Assembly:
    a = cq.Assembly(name="arty-a7")
    a.add(box(0, 0, 109, 87, -ARTY_THICK, 0), name="pcb", color=ARTY_WHITE)
    w, y0, y1, legs, tall = HOST_BODY
    for name, cx in zip("ABCD", HOST_CENTRES):
        a.add(box(cx - w / 2, y0, cx + w / 2, y1, legs, legs + tall), name=f"pmod-J{name}", color=BLACK)
        # The two rows of six holes in the face, as a dark slot each.
        for row in (4.53, 7.07):
            a.add(box(cx - 6.35 - 0.5, y1 - 0.3, cx + 6.35 + 0.5, y1 + 0.02, row - 0.5, row + 0.5),
                  name=f"pmod-J{name}-row{row}", color=GREY)
    a.add(box(-0.24, 34.56, 26.057, 53.4, 0, 13.5), name="ethernet", color=SILVER)
    a.add(box(-0.65, 61.32, 4.56, 68.76, 0, 3.0), name="usb", color=SILVER)
    a.add(box(42.0, 32.0, 65.0, 55.0, 0, 2.5), name="fpga", color=BLACK)
    a.add(box(-1.0, 14.0, 13.0, 23.0, 0, 11.0), name="power-jack", color=BLACK)
    # The shield sockets, double rows on the Arduino's 1.9 inch spacing
    # across the right half of the board: the digital line below the
    # Pmod hosts, the power and analogue line above the buttons.  Placed
    # from a photograph, not a drawing.
    a.add(box(57.0, 61.6, 105.3, 66.68, 0, 8.5), name="shield-digital", color=BLACK)
    a.add(box(66.0, 13.34, 86.3, 18.42, 0, 8.5), name="shield-power", color=BLACK)
    a.add(box(90.0, 13.34, 105.3, 18.42, 0, 8.5), name="shield-analog", color=BLACK)
    for i in range(4):
        a.add(box(8.16 + 7.0 * i, 3.195, 9.76 + 7.0 * i, 4.803, 0, 1.0), name=f"rgb-led{i}", color=SILVER)
        a.add(box(8.16 + 7.0 * i, 9.545, 9.76 + 7.0 * i, 10.46, 0, 0.6), name=f"led{i}", color=SILVER)
        a.add(box(66.0 + 9.0 * i, 3.0, 72.0 + 9.0 * i, 9.0, 0, 3.5), name=f"button{i}", color=BLACK)
        a.add(box(35.0 + 5.0 * i, 8.0, 38.0 + 5.0 * i, 16.0, 0, 4.5), name=f"switch{i}", color=BLACK)
    for i, (x, y) in enumerate(ARTY_FEET):
        a.add(cq.Workplane("XY").circle(ARTY_FEET_DIA / 2).extrude(ARTY_FEET_TALL)
              .translate((x, y, -ARTY_THICK - ARTY_FEET_TALL)), name=f"foot{i}", color=RUBBER)
    return a


def placed(a: cq.Assembly, rotate_z: float, shift: tuple[float, float, float]) -> cq.Assembly:
    """The assembly turned about its own origin, then moved, as a new assembly."""
    out = cq.Assembly(name=a.name)
    for child in a.children:
        shape = child.obj.rotate((0, 0, 0), (0, 0, 1), rotate_z).translate(shift)
        out.add(shape, name=child.name, color=child.color)
    return out


def write_vrml(a: cq.Assembly, path: Path) -> None:
    """The assembly as VRML 2: each part a triangle mesh with a material
    of its colour and its SHINE.  KiCad reads a VRML model in tenths of
    an inch, so the millimetres are divided by 2.54."""
    out = ["#VRML V2.0 utf8"]
    for child in a.children:
        r, g, b = child.color.toTuple()[:3]
        specular, shininess = SHINE.get((r, g, b), DULL)
        vertices, triangles = child.obj.val().tessellate(0.05)
        points = ", ".join(f"{v.x / 2.54:.4f} {v.y / 2.54:.4f} {v.z / 2.54:.4f}" for v in vertices)
        index = ", ".join(f"{i}, {j}, {k}, -1" for i, j, k in triangles)
        out.append(
            f"Shape {{ appearance Appearance {{ material Material {{ diffuseColor {r:.3f} {g:.3f} {b:.3f} "
            f"specularColor {specular:.2f} {specular:.2f} {specular:.2f} shininess {shininess:.2f} "
            f"ambientIntensity 0.3 }} }} geometry IndexedFaceSet {{ solid FALSE creaseAngle 0.5 "
            f"coord Coordinate {{ point [ {points} ] }} coordIndex [ {index} ] }} }}")
    path.write_text("\n".join(out) + "\n")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    pi = placed(pi4b(), 180, (PI_ROT_ORIGIN[0], PI_ROT_ORIGIN[1], PI_TOP_Z))
    arty = placed(arty_a7(), 0, (ARTY_SHIFT[0], ARTY_SHIFT[1], ARTY_TOP_Z))
    for a, name in ((pi, "rpi4b"), (arty, "arty-a7")):
        path = OUT / f"{name}.step"
        a.export(str(path))
        print(f"wrote {path.relative_to(ROOT)}")
        write_vrml(a, path.with_suffix(".wrl"))
        print(f"wrote {path.with_suffix('.wrl').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
