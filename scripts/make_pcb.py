#!/usr/bin/env python3
"""Build rpi-pmod-adapter.kicad_pcb from the schematic's netlist, under
KiCad's own Python.

The shape is the Raspmod THT board's (mithro/tinytapeout-demoboard-to-raspi,
boards/tht): a body along the Pi's 40-pin header with the three Pmod plugs
on its far edge, a tab out past pin 40 that stands clear of a Pi 3B+/4B's
PoE header, every corner rounded, R2 outside and R1 inside.  The socket
goes on the underside onto the Pi, the plugs' bodies sit under the board,
and the two M2.5 holes land on the Pi's MT4 and MT3.  The new parts go on
top: the ID EEPROM with its passives, test point and write-protect jumper
on the tab, and a VCC jumper in the gap beside each plug.

Every footprint carries its schematic symbol's uuid as its path and every
pad its net, both read from the netlist kicad-cli exported from the
schematic (tmp/netlist.net), so KiCad's schematic parity check holds.
No tracks yet: routing is the next step.

KIID's generator is seeded so a rerun writes the same uuids;
scripts/check_pcb.py proves what is on the board.

Run: scripts/kicad10.sh pcb
"""

from __future__ import annotations

import argparse
import json
import sys
import zlib
from pathlib import Path
from typing import NamedTuple

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import labels  # noqa: E402

import sexp
from sexp import find, find_all

ROOT = Path(__file__).resolve().parent.parent
NAME = "rpi-pmod-adapter"
TITLE = "RPi Pmod adapter"
DATE = "2026-12-21"
REV = "v0"
COMPANY = "mithro/rpi-pmod-adapter"

#: Tab frame: x' along the header, y' up from the plug edge; KiCad x =
#: x' + FX, KiCad y = FY - y'.  The Pi's header pin 1 is at (57.28, 27.04).
FX, FY = 78.6, 73.1

#: Counter-clockwise, (x', y', corner radius): the body from x' 0.65 to
#: 65.65 by y' 0 to 29.5, the tab out to -19.35 up to y' 22.
OUTLINE = [(-19.35, 0, 2), (65.65, 0, 2), (65.65, 29.5, 2), (0.65, 29.5, 2),
           (0.65, 22.0, 1), (-19.35, 22.0, 2)]

#: Footprint libraries: the project's own two, then KiCad's.
LIBS = {
    NAME: ROOT / f"{NAME}.pretty",
    "TinyTapeout": ROOT / "tinytapeout-kicad-libs/footprints/TinyTapeout.pretty",
}
KICAD_FOOTPRINTS = Path("/usr/share/kicad/footprints")
#: The Tiny Tapeout plug's model is a KiCad 6 .wrl that KiCad 10's image
#: does not carry; the same header's STEP model is, at the same origin.
UNDER_PLUG_MODEL = ("${KICAD10_3DMODEL_DIR}/Connector_PinHeader_2.54mm.3dshapes/"
                    "PinHeader_2x06_P2.54mm_Horizontal.step")

EDGE_WIDTH = 0.05
THICKNESS = 1.6
JUSTIFY = {"left": pcbnew.GR_TEXT_H_ALIGN_LEFT, "center": pcbnew.GR_TEXT_H_ALIGN_CENTER,
           "right": pcbnew.GR_TEXT_H_ALIGN_RIGHT}


class Placement(NamedTuple):
    x: float            # tab frame, the footprint's origin
    y: float
    rot: float          # degrees, KiCad's sense (anticlockwise on screen)
    flip: bool = False  # mirrored left-right onto the back


#: The plugs' pad 1, one plug per Pmod: at -90 the plug puts pads 1 to 6
#: along y' 5.40 from x' here down, 7 to 12 at 2.86, so the pad fields
#: are x' 1.44-14.14, 24.30-37.00 and 47.16-59.86.
PLUG_PIN1_X = (14.14, 37.00, 59.86)
PLUG_PIN1_Y = 5.40

PLACE = {
    # Flipped left-right and turned 90 puts pad 2 towards the plugs and
    # pad 39 towards x' 0, as on the Pi.
    "J1": Placement(57.28, 27.04, 90, flip=True),
    "J2": Placement(PLUG_PIN1_X[0], PLUG_PIN1_Y, -90),
    "J3": Placement(PLUG_PIN1_X[1], PLUG_PIN1_Y, -90),
    "J4": Placement(PLUG_PIN1_X[2], PLUG_PIN1_Y, -90),
    "H1": Placement(4.15, 25.81, 0),
    "H2": Placement(62.15, 25.81, 0),
    # The VCC jumpers, in the gaps between the plug pad fields and past
    # the last one, pin 1 (the plug's VCC) above pin 2 (3V3), their
    # courtyards above the plugs' (which reach y' 7.24).
    "JP1": Placement(19.20, 12.0, 0),
    "JP2": Placement(42.10, 12.0, 0),
    "JP3": Placement(62.90, 12.0, 0),
    # The ID EEPROM on the tab: pin 1 top left, VCC (pin 8) top right with
    # C1 beside it, the pull-ups in a row below, WP's jumper and test
    # point along the bottom.
    "U1": Placement(-10.0, 15.5, 0),
    "C1": Placement(-4.0, 17.4, 0),
    "R1": Placement(-15.0, 9.5, 90),
    "R2": Placement(-12.0, 9.5, 90),
    "R3": Placement(-9.0, 9.5, 90),
    "JP4": Placement(-3.0, 9.5, 0),
    "TP1": Placement(-16.5, 4.0, 0),
}


def at(x: float, y: float) -> pcbnew.VECTOR2I:
    """Tab frame to KiCad's nanometres, rounded: VECTOR2I_MM truncates, so
    73.1 - 5.4 would land a nanometre short, at 67.699999."""
    return pcbnew.VECTOR2I(round((x + FX) * 1e6), round((FY - y) * 1e6))


# --- the outline -----------------------------------------------------------

def corner_arcs(outline):
    """Each corner's tangent points and the arc's mid-point, tab frame.

    The tangent points are r along each side from the vertex; the centre
    is the vertex's opposite corner of the square they span, and the arc's
    middle r from it towards the vertex.  A concave corner is the same
    construction: its centre falls outside the board, so its arc adds the
    fillet instead of cutting the corner.
    """
    n = len(outline)
    out = []
    for i, (vx, vy, r) in enumerate(outline):
        ends = []
        for j in (i - 1, (i + 1) % n):
            qx, qy, _ = outline[j]
            length = abs(qx - vx) + abs(qy - vy)        # sides are axis-aligned
            ends.append((vx + r * (qx - vx) / length, vy + r * (qy - vy) / length))
        (ax, ay), (bx, by) = ends
        cx, cy = ax + bx - vx, ay + by - vy
        mid = (cx + (vx - cx) * 2 ** -0.5, cy + (vy - cy) * 2 ** -0.5)
        out.append((ends[0], mid, ends[1]))
    return out


def edge(board: pcbnew.BOARD, shape, *points) -> None:
    item = pcbnew.PCB_SHAPE(board, shape)
    if shape == pcbnew.SHAPE_T_ARC:
        item.SetArcGeometry(*(at(*p) for p in points))
    else:
        item.SetStart(at(*points[0]))
        item.SetEnd(at(*points[1]))
    item.SetLayer(pcbnew.Edge_Cuts)
    item.SetWidth(pcbnew.FromMM(EDGE_WIDTH))
    board.Add(item)


def add_outline(board: pcbnew.BOARD, outline) -> None:
    arcs = corner_arcs(outline)
    for i, (_, _, end) in enumerate(arcs):
        edge(board, pcbnew.SHAPE_T_SEGMENT, end, arcs[(i + 1) % len(arcs)][0])
    for arc in arcs:
        edge(board, pcbnew.SHAPE_T_ARC, *arc)


# --- the netlist -----------------------------------------------------------

class Part(NamedTuple):
    ref: str
    value: str
    footprint: str   # "lib:name"
    uuid: str        # the schematic symbol's
    nets: dict[str, str]  # pad number -> net name
    fields: dict[str, str]  # the symbol's Description and Datasheet


def read_netlist(path: Path) -> list[Part]:
    doc = sexp.parse(path.read_text())
    nets: dict[tuple[str, str], str] = {}
    for net in find_all(find(doc, "nets"), "net"):
        name = str(find(net, "name")[1])
        for node in find_all(net, "node"):
            nets[(str(find(node, "ref")[1]), str(find(node, "pin")[1]))] = name
    parts = []
    for comp in find_all(find(doc, "components"), "comp"):
        ref = str(find(comp, "ref")[1])
        fields = {}
        for field in find_all(find(comp, "fields") or [], "field"):
            fname = str(find(field, "name")[1])
            if fname in ("Description", "Datasheet"):
                fields[fname] = str(field[2]) if len(field) > 2 else ""
        parts.append(Part(ref, str(find(comp, "value")[1]), str(find(comp, "footprint")[1]),
                          str(find(comp, "tstamps")[1]),
                          {pin: net for (r, pin), net in nets.items() if r == ref}, fields))
    return parts


# --- the board -------------------------------------------------------------

def load_footprint(fpid: str) -> pcbnew.FOOTPRINT:
    lib, name = fpid.split(":")
    path = LIBS.get(lib, KICAD_FOOTPRINTS / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(str(path), name)
    if fp is None:
        raise SystemExit(f"{fpid} not found in {path}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def add_part(board: pcbnew.BOARD, part: Part, nets: dict[str, pcbnew.NETINFO_ITEM]) -> pcbnew.FOOTPRINT:
    p = PLACE[part.ref]
    fp = load_footprint(part.footprint)
    fp.SetReference(part.ref)
    fp.SetValue(part.value)
    fp.SetPath(pcbnew.KIID_PATH("/" + part.uuid))
    # The symbol's text fields, so KiCad's parity check finds them equal.
    for field in fp.GetFields():
        if field.GetName() in part.fields:
            field.SetText(part.fields[field.GetName()])
    # Flip needs the footprint on a board; KiCad crashes otherwise.
    board.Add(fp)
    pos = at(p.x, p.y)
    fp.SetPosition(pos)
    if p.flip:
        fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(p.rot)
    if part.ref in labels.JUMPER_X:
        # The library puts the reference above the header, under the
        # socket's label bands: below it instead.  After the placement:
        # SetPosition moves the footprint's texts along with it.
        fp.Reference().SetPosition(at(p.x, labels.JUMPER_REF_Y))
    if part.ref in ("H1", "H2"):
        # Their references would sit above the lands, over the edge, and
        # say nothing a hole needs said.
        fp.Reference().SetVisible(False)
    for pad in fp.Pads():
        net = part.nets.get(pad.GetNumber())
        if net is not None:
            pad.SetNet(nets[net])
    # By index: iterating the vector hands out copies, and the edit is lost.
    models = fp.Models()
    for i in range(len(models)):
        if models[i].m_Filename.endswith("PinHeader_2x06_P2.54mm_Horizontal.wrl"):
            models[i].m_Filename = UNDER_PLUG_MODEL
    return fp


def add_labels(board: pcbnew.BOARD) -> None:
    """The silk, from labels.py: every hole and pad named."""
    for text, x, y, angle, justify, size in labels.labels():
        item = pcbnew.PCB_TEXT(board)
        item.SetText(text)
        item.SetLayer(pcbnew.F_SilkS)
        item.SetTextSize(pcbnew.VECTOR2I_MM(size, size))
        item.SetTextThickness(pcbnew.FromMM(labels.SMALL_STROKE if size == labels.SMALL
                                            else labels.TITLE_STROKE))
        item.SetTextAngle(pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T))
        item.SetHorizJustify(JUSTIFY[justify])
        item.SetPosition(at(x, y))
        board.Add(item)


def build(netlist: Path, pcb: Path) -> None:
    parts = read_netlist(netlist)
    missing = sorted(set(p.ref for p in parts) - set(PLACE))
    extra = sorted(set(PLACE) - set(p.ref for p in parts))
    if missing or extra:
        raise SystemExit(f"placements: missing {missing}, not in the schematic {extra}")
    # Same seed, same uuids: a regenerated board is the same file.
    pcbnew.KIID.SeedGenerator(zlib.crc32(NAME.encode()))
    board = pcbnew.NewBoard(str(pcb))
    board.SetCopperLayerCount(2)
    board.GetDesignSettings().SetBoardThickness(pcbnew.FromMM(THICKNESS))
    tb = board.GetTitleBlock()
    tb.SetTitle(TITLE)
    tb.SetRevision(REV)
    tb.SetDate(DATE)
    tb.SetCompany(COMPANY)

    nets: dict[str, pcbnew.NETINFO_ITEM] = {}
    for name in sorted({n for p in parts for n in p.nets.values()}):
        nets[name] = pcbnew.NETINFO_ITEM(board, name)
        board.Add(nets[name])
    add_outline(board, OUTLINE)
    for part in sorted(parts, key=lambda p: p.ref):
        add_part(board, part, nets)
    add_labels(board)

    pcbnew.SaveBoard(str(pcb), board)
    # The local settings (open layers, last view) are the user's, not the
    # board's.
    pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)
    print(f"wrote {pcb}: {len(parts)} parts, {len(nets)} nets")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--netlist", type=Path, default=ROOT / "tmp/netlist.net")
    ap.add_argument("--out", type=Path, default=ROOT / f"{NAME}.kicad_pcb")
    args = ap.parse_args()
    build(args.netlist, args.out)


if __name__ == "__main__":
    main()
