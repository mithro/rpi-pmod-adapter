#!/usr/bin/env python3
"""Build rpi-pmod-adapter.kicad_pcb from the schematic's netlist, under
KiCad's own Python.

The shape is the HAT's: 65 mm along the Pi's 40-pin header by 29.5 mm,
every corner R2, the socket along one long edge and the three Pmod plugs
along the other, as on the Raspmod THT board (mithro/tinytapeout-
demoboard-to-raspi, boards/tht) less its tab.  The socket goes on the
underside onto the Pi, the plugs' bodies sit under the board, and the two
M2.5 holes land on the Pi's MT4 and MT3.  A VCC jumper stands in the plug
rows on each plug's VCC side; the ID EEPROM and its pull-ups are on the
back just below the socket's body, with the write-protect jumper on the
front below them, between two plugs' titles.

Every footprint carries its schematic symbol's uuid as its path and every
pad its net, both read from the netlist kicad-cli exported from the
schematic (tmp/netlist.net), so KiCad's schematic parity check holds.
The tracks and vias come from routes.json, which scripts/route_pcb.py
solves from the pads and the silk this script dumps to tmp/pads.json;
without it the board is placed but unrouted.  The routes are drawn with
45-degree corners, each net one width from end to end (the power nets
wider than the signals), and the via of scripts/copper.py.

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

import copper  # noqa: E402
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
#: x' + FX, KiCad y = FY - y'.  The Pi's header pin 1 is at (57.32, 26.99), on the routing grid (column 44, row 17): every socket pin is on a grid node, so a track meets it square on.
FX, FY = 78.6, 73.1

#: Counter-clockwise, (x', y', corner radius): a Pi HAT's rounded
#: rectangle, x' 0 to 65.65 by y' 0 to 29.5, no tab.
OUTLINE = [(0.0, 0, 1.5), (65.65, 0, 1.5), (65.65, 29.5, 1.5), (0.0, 29.5, 1.5)]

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


def GX(c: float) -> float:
    """The routing grid's column c, tab frame x'."""
    return 1.44 + 1.27 * c


def GY(r: float) -> float:
    """The routing grid's row r, tab frame y'."""
    return 5.40 + 1.27 * r


class Placement(NamedTuple):
    x: float            # tab frame, the footprint's origin
    y: float
    rot: float          # degrees, KiCad's sense (anticlockwise on screen)
    flip: bool = False  # mirrored left-right onto the back


#: The plugs' origins (pads 6 and 12), one plug per Pmod: at -90 the
#: plug puts pads 12 to 7 along y' 5.40 (its origin's row) from x' here
#: down and 6 to 1 at 2.86, nearest the plug edge.  Hung under the board
#: that row is the upper one, where the host's pins 1 to 6 are
#: (Digilent's Pmod specification 1.3.1, "pins 1-6 (i.e. the upper row
#: of pins)"), and its figures 2 and 5 put a host's pin 1, and the pin 1
#: of the plug that meets it, at the end to the left of the host's
#: opening seen from above: here the x' 1.44 end, with VCC at x' 14.14.
#: That is why the plug is the project's own renumbering of Tiny
#: Tapeout's PMODPeriph2B_UNDER, whose pin 1 is on the inner row at the
#: other end.  The plugs are 22.86 apart, the 0.9 in the specification
#: mandates between host ports along a board edge and between a module's
#: plugs (section 4, "Peripheral modules with multiple male connectors
#: must also have them spaced on 0.9" centers"), and where Pat Deegan's
#: board has them: pad fields x' 1.44-14.14, 24.30-37.00 and 47.16-59.86
#: (routing grid columns 0-10, 18-28 and 36-46), each with its VCC jumper
#: three columns right of its VCC pads.
PLUG_X = (GX(10), GX(28), GX(46))
PLUG_ROW12_Y = GY(0)

#: An 0603's pads are this far either side of its middle.
R_PAD = 0.825

PLACE = {
    # Flipped left-right and turned 90 puts pad 2 towards the plugs and
    # pad 39 towards x' 0, as on the Pi.
    "J1": Placement(GX(44), GY(17), 90, flip=True),
    "J2": Placement(PLUG_X[0], PLUG_ROW12_Y, -90),
    "J3": Placement(PLUG_X[1], PLUG_ROW12_Y, -90),
    "J4": Placement(PLUG_X[2], PLUG_ROW12_Y, -90),
    "H1": Placement(4.19, 25.76, 0),      # the Pi's MT4 and MT3, from pin 1: (-53.13, -1.23) and (4.87, -1.23)
    "H2": Placement(62.19, 25.76, 0),
    # The VCC jumpers stand in the plug rows like one more plug column,
    # on the VCC side of each plug (its pads 6 and 12, at the right seen
    # from above): pin 1 (the plug's VCC) in the inner row, level with
    # the plug's pins 7-12, pin 2 (3V3) in the outer, nearest the plug
    # edge, on the routing grid (see route_pcb.py: x' 1.44 +
    # 1.27 c, y' 5.40 + 1.27 r), three columns after the field so the
    # courtyards clear, out of the channel between the socket and the plugs.
    "JP1": Placement(GX(13), GY(0), 180, flip=True),
    "JP2": Placement(GX(31), GY(0), 180, flip=True),
    "JP3": Placement(GX(49), GY(0), 180, flip=True),
    # The ID EEPROM on the back below the socket's body, under the ID
    # pins (27 and 28, column 18), its pins along the columns and on
    # routing rows 8 to 11: 1-4 (GND) at column 16, under the socket's
    # GND pin 30, and 8 to 5 (VCC, WP, SCL, SDA) at column 20, its
    # middle on column 18, the one line a track runs on under its
    # body.  ID_SC comes straight down that line from pin 28 and WP
    # runs on down it to the write-protect jumper.  The pull-ups lie
    # right of it, two rows apart as 0603 courtyards need: pad 1 (3V3)
    # on column 24, where one 3V3 track joins the three, pad 2 (the
    # signal) facing the chip; R2 level with its pin, R1 a row above
    # its and R3 a row below.  The write-protect jumper on the front,
    # below the chip and left of it, between the frames of the Out and
    # Bidir plugs' titles: pin 1 (WP) on column 15, pin 2 (GND) on
    # column 13, both on row 5.
    "U1": Placement(GX(18), GY(9.5), 0, flip=True),
    "R1": Placement(GX(24) - R_PAD, GY(12), 180, flip=True),
    "R2": Placement(GX(24) - R_PAD, GY(10), 180, flip=True),
    "R3": Placement(GX(24) - R_PAD, GY(8), 180, flip=True),
    "JP4": Placement(GX(15), GY(5), 90, flip=True),    # flipped, a quarter turn the other way puts pin 2 on the same side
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
    dnp: bool        # do not populate: the board house leaves the part off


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
                          {pin: net for (r, pin), net in nets.items() if r == ref}, fields,
                          any(str(find(prop, "name")[1]).lower() == "dnp" for prop in find_all(comp, "property"))))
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
    fp.SetDNP(part.dnp)
    # Flip needs the footprint on a board; KiCad crashes otherwise.
    board.Add(fp)
    pos = at(p.x, p.y)
    fp.SetPosition(pos)
    if p.flip:
        fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(p.rot)
    if part.ref in labels.REF_AT:
        # Where the library's reference position would meet a label or
        # another part, and small enough to fit there.  After the
        # placement: SetPosition moves the footprint's texts along with
        # it; the angle is in the footprint's frame, hence the flip.
        x, y, angle, size = labels.REF_AT[part.ref]
        ref = fp.Reference()
        ref.SetPosition(at(x, y))
        ref.SetTextSize(pcbnew.VECTOR2I_MM(size, size))
        ref.SetTextThickness(pcbnew.FromMM(labels.SMALL_STROKE if size <= labels.SMALL else labels.TITLE_STROKE))
        ref.SetKeepUpright(False)             # or KiCad turns a text set half a turn back
        if part.ref in labels.FRONT_REFS:
            # A jumper is fitted under the board and set from above,
            # where its pins are named: its reference stays with them.
            ref.SetLayer(pcbnew.F_SilkS)
            ref.SetMirrored(False)
        ref.SetTextAngleDegrees(angle)        # absolute, not the footprint's
    if part.ref in labels.HIDDEN_REFS:
        # The holes' references would sit over the edge and say nothing
        # a hole needs said; the passives' have no room in the cluster.
        fp.Reference().SetVisible(False)
    for pad in fp.Pads():
        net = part.nets.get(pad.GetNumber())
        if net is not None:
            pad.SetNet(nets[net])
        if (part.ref, pad.GetNumber()) in NO_BACK_PAD:
            # KiCad puts a plated hole's pad on every copper layer,
            # whatever its layer set says; its size on the back is its
            # own.  As wide as the hole, it is no copper at all.
            pad.Padstack().SetMode(pcbnew.PADSTACK.MODE_FRONT_INNER_BACK)
            for layer in (pcbnew.In1_Cu, pcbnew.B_Cu):
                pad.SetSize(layer, pad.GetDrillSize())
    # By index: iterating the vector hands out copies, and the edit is lost.
    models = fp.Models()
    for i in range(len(models)):
        if models[i].m_Filename.endswith("PinHeader_2x06_P2.54mm_Horizontal.wrl"):
            models[i].m_Filename = UNDER_PLUG_MODEL
    return fp


def knockout_block(item: pcbnew.PCB_TEXT) -> pcbnew.BOX2I:
    """The solid block KiCad draws round a knocked-out text: its ink and
    a margin of half its stroke or a ninth of its height, whichever is
    more.  GetBoundingBox() is the text's line box, taller than that."""
    bb = item.GetEffectiveTextShape().BBox()
    bb.Inflate(max(item.GetTextThickness() // 2, item.GetTextSize().y // 9))
    return bb


def add_plug_frame(board: pcbnew.BOARD, title: pcbnew.PCB_TEXT, leg1_x: float) -> None:
    """Round a plug's title block (labels.py, PLUG_TITLE_Y): the frame
    from the leg at pad 1's end, along the block's far edge, to the leg
    at pad 6's end, the corner the block stands in filled in, and the
    bar behind the GND pads."""
    mm = pcbnew.FromMM
    bb = knockout_block(title)
    stroke, r = mm(labels.FRAME_STROKE), mm(labels.FRAME_RADIUS)
    far = bb.GetTop() + stroke // 2                       # KiCad's y of the frame's far side: its outer edge the block's
    x1 = at(leg1_x, 0).x
    x6 = at(leg1_x + labels.FRAME_DX[0] + 5 * labels.PITCH + labels.FRAME_DX[1], 0).x
    d = int(r * (1 - 0.70710678))
    V = pcbnew.VECTOR2I
    shapes = []

    def segment(a, b):
        seg = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(V(*a))
        seg.SetEnd(V(*b))
        shapes.append(seg)

    def arc(a, mid, b):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(V(*a), V(*mid), V(*b))
        shapes.append(s)

    segment((x1, at(0, labels.FRAME_LEG_Y[0]).y), (x1, far + r))
    arc((x1, far + r), (x1 + d, far + d), (x1 + r, far))
    segment((x1 + r, far), (x6 - r, far))
    arc((x6 - r, far), (x6 - d, far + d), (x6, far + r))
    segment((x6, far + r), (x6, at(0, labels.FRAME_LEG_Y[1]).y))
    # The corner between the block and the frame, filled as the
    # demoboard fills it: the quarter circle, then down the leg to the
    # block's pad-side edge and back along the block's end.
    import math
    quarter = [(x1 + r - int(r * math.cos(math.radians(t))), far + r - int(r * math.sin(math.radians(t))))
               for t in range(90, -1, -10)]
    fill = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_POLY)
    fill.SetPolyPoints([V(*p) for p in quarter + [(x1, bb.GetBottom()), (bb.GetLeft(), bb.GetBottom()),
                                                  (bb.GetLeft(), far)]])
    fill.SetFilled(True)
    shapes.append(fill)
    gnd_x = leg1_x + labels.FRAME_DX[0] + 4 * labels.PITCH
    bar = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    bar.SetStart(at(gnd_x - labels.GND_BAR_WIDTH / 2, labels.GND_BAR_Y[1]))
    bar.SetEnd(at(gnd_x + labels.GND_BAR_WIDTH / 2, labels.GND_BAR_Y[0]))
    bar.SetFilled(True)
    shapes.append(bar)
    for s in shapes:
        s.SetLayer(title.GetLayer())
        s.SetWidth(stroke if s is not bar else 0)
        board.Add(s)


#: Pads with no copper on the back.  The socket's two 5V pins join
#: nothing and are soldered on the front, where the socket's pins come
#: through; without their back pads the 3V3 that leaves pin 1 round the
#: socket's end has pin 2's plated hole beside it, 0.57 mm away, and
#: not a 5V pad at 0.22 mm.
NO_BACK_PAD = {("J1", "2"), ("J1", "4")}

def add_labels(board: pcbnew.BOARD) -> None:
    """The silk, from labels.py: every hole and pad named, the rails
    marked out (GND knocked out, VCC/3V3/5V boxed) and the version."""
    for text, x, y, angle, justify, size, side in labels.labels():
        item = pcbnew.PCB_TEXT(board)
        item.SetText(text)
        item.SetLayer(pcbnew.F_SilkS if side == "F" else pcbnew.B_SilkS)
        if side == "B":
            item.SetMirrored(True)
        w, h = size if isinstance(size, tuple) else (size, size)
        item.SetTextSize(pcbnew.VECTOR2I_MM(w, h))
        plug_title = size == labels.PLUG_TITLE_BOX and text in labels.TT_TITLE.values()
        plug_bank = size == labels.PLUG_BANK_SIZE and text in labels.TT_TITLE
        item.SetTextThickness(pcbnew.FromMM(labels.PLUG_TITLE_STROKE if plug_title
                                            else labels.PLUG_BANK_STROKE if plug_bank
                                            else labels.TITLE_STROKE if h == labels.TITLE_SIZE
                                            else labels.SMALL_STROKE))
        if plug_title or plug_bank:
            item.SetBold(True)
            justify = "center"       # set by its ink, below
        item.SetTextAngle(pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T))
        item.SetHorizJustify(JUSTIFY[justify])
        item.SetPosition(at(x, y))
        kind = labels.rail_kind(text) if size == labels.RAIL_SIZE else None
        if kind == "gnd" or plug_title:
            item.SetIsKnockout(True)
        board.Add(item)
        if plug_title or plug_bank:
            # By its ink: its end at pad 1's end in from the frame's leg
            # at x', its pad-side edge at y'.  KiCad's x grows with x',
            # its y against y', so "left" is pad 1's end and "bottom"
            # the pad side.
            bb = knockout_block(item) if plug_title else item.GetEffectiveTextShape().BBox()
            inset = labels.FRAME_BLOCK_IN if plug_title else labels.FRAME_NAME_IN
            item.Move(pcbnew.VECTOR2I(at(x + inset, y).x - bb.GetLeft(), at(x, y).y - bb.GetBottom()))
        if plug_title:
            add_plug_frame(board, item, x)
        if kind == "vcc":
            # Round the letters' ink, not the text's bounding box, which
            # is half as tall again: the gap of bare board, then the
            # stroke's own half-width, out from the ink on every side.
            bb = item.GetEffectiveTextShape().BBox()
            m = pcbnew.FromMM(labels.RAIL_BOX_GAP + labels.SMALL_STROKE / 2)
            box = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
            box.SetStart(pcbnew.VECTOR2I(bb.GetLeft() - m, bb.GetTop() - m))
            box.SetEnd(pcbnew.VECTOR2I(bb.GetRight() + m, bb.GetBottom() + m))
            box.SetLayer(item.GetLayer())
            box.SetWidth(pcbnew.FromMM(labels.SMALL_STROKE))
            board.Add(box)


def merge_plug_silk(board: pcbnew.BOARD) -> None:
    """Each plug's title, frame and filled corner made one piece of silk,
    and each GND bar one with the two GND labels it joins, cut back
    round the GND pads.  Drawn apart, as add_labels and add_plug_frame
    leave them, KiCad's DRC reports every place two of them touch and
    every pad a bar lies over.  A knocked-out text becomes its block
    with the letters cut out of it; the silk inside a letter (an O's
    middle) is a piece of its own, a stroke's width from the block, so
    the bars' GND labels are drawn with a stroke of the silk clearance
    and not the thinner one of the other labels."""
    err = pcbnew.FromMM(0.002)
    silk = pcbnew.F_SilkS

    def poly_of(item):
        out = pcbnew.SHAPE_POLY_SET()
        if isinstance(item, pcbnew.PCB_TEXT):
            item.TransformTextToPolySet(out, 0, err, pcbnew.ERROR_INSIDE)
        else:
            item.TransformShapeToPolygon(out, silk, 0, err, pcbnew.ERROR_INSIDE)
        return out

    def add(poly):
        # One outline a shape: the board file keeps a polygon's first
        # outline only.  Fractured, an outline carries its holes.
        poly.Simplify()
        poly.Fracture()
        for i in range(poly.OutlineCount()):
            chain = poly.Outline(i)
            shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_POLY)
            shape.SetPolyPoints([chain.CPoint(j) for j in range(chain.PointCount())])
            shape.SetFilled(True)
            shape.SetWidth(0)
            shape.SetLayer(silk)
            board.Add(shape)

    drawings = [d for d in board.GetDrawings() if d.GetLayer() == silk]
    texts = [d for d in drawings if isinstance(d, pcbnew.PCB_TEXT)]
    shapes = [d for d in drawings if isinstance(d, pcbnew.PCB_SHAPE)]
    bars = [d for d in shapes if d.GetShape() == pcbnew.SHAPE_T_RECT and d.IsSolidFill()]
    frames = [d for d in shapes if d.GetShape() != pcbnew.SHAPE_T_RECT]
    pads = [pad for fp in board.Footprints() for pad in fp.Pads()]
    titles = [t for t in texts if t.IsKnockout() and t.GetText() in labels.TT_TITLE.values()]
    polys = [poly_of(t) for t in titles]
    for shape in frames:
        # A frame's piece belongs to the title it is nearest along the board.
        x = shape.GetBoundingBox().Centre().x
        i = min(range(len(titles)), key=lambda k: abs(knockout_block(titles[k]).Centre().x - x))
        polys[i].BooleanAdd(poly_of(shape))
        board.Remove(shape)
    for title, poly in zip(titles, polys):
        board.Remove(title)
        add(poly)
    for bar in bars:
        poly = poly_of(bar)
        box = bar.GetBoundingBox()
        for pad in pads:
            if box.Contains(pad.GetPosition()):
                hole = pcbnew.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(hole, pcbnew.F_Cu, pcbnew.FromMM(labels.GND_BAR_PAD_GAP)
                                            + pad.GetSolderMaskExpansion(pcbnew.F_Mask), err, pcbnew.ERROR_OUTSIDE)
                poly.BooleanSubtract(hole)
        joined = [t for t in texts if t.GetText() == "GND" and t.IsKnockout() and box.Intersects(knockout_block(t))]
        if len(joined) != 2:
            raise SystemExit(f"a GND bar joins {len(joined)} GND labels, not 2")
        for label in joined:
            label.SetTextThickness(pcbnew.FromMM(labels.GND_BAR_LABEL_STROKE))
            poly.BooleanAdd(poly_of(label))
            board.Remove(label)
        board.Remove(bar)
        add(poly)

def tab(pos: pcbnew.VECTOR2I) -> tuple[float, float]:
    """KiCad's nanometres back to the tab frame."""
    return (round(pcbnew.ToMM(pos.x) - FX, 3), round(FY - pcbnew.ToMM(pos.y), 3))


def silk_of(board: pcbnew.BOARD) -> list[dict]:
    """The silk's lettering, tab frame, for the router, which keeps vias
    out from under it (copper.silk_clear): a label or a visible
    reference as the box of its ink (a knockout's whole block; the
    version's as long as labels.DESCRIBE_ROOM) and a rail's box as its
    four strokes.  The footprints' outlines are left out: a tented via
    under a thin line does it no harm, and the socket's outline alone
    would close a whole row of the grid to vias."""
    silk_layers = {pcbnew.F_SilkS: "F", pcbnew.B_SilkS: "B"}
    out = []

    def rect(side, bb, room=None):
        x0, y1 = tab(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop()))
        x1, y0 = tab(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
        if room is not None:
            x0 = round(x1 - room, 3)      # the version is turned half a turn: it runs leftwards from its start
        out.append({"side": side, "kind": "rect", "x0": x0, "y0": y0, "x1": x1, "y1": y1})

    def line(side, a, b, width):
        (x0, y0), (x1, y1) = tab(a), tab(b)
        out.append({"side": side, "kind": "line", "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                    "width": round(pcbnew.ToMM(width), 3)})

    def add(item):
        side = silk_layers.get(item.GetLayer())
        if side is None:
            return
        if isinstance(item, (pcbnew.PCB_TEXT, pcbnew.PCB_FIELD)):
            if not item.IsVisible():
                return
            if item.IsKnockout():
                rect(side, item.GetBoundingBox())
            else:
                rect(side, item.GetEffectiveTextShape().BBox(),
                     labels.DESCRIBE_ROOM if item.GetText() == labels.DESCRIBE[0] else None)
        elif isinstance(item, pcbnew.PCB_SHAPE):
            if item.GetShape() == pcbnew.SHAPE_T_SEGMENT:
                line(side, item.GetStart(), item.GetEnd(), item.GetWidth())
            elif item.GetShape() == pcbnew.SHAPE_T_RECT and not item.IsSolidFill():
                corners = list(item.GetRectCorners())
                for a, b in zip(corners, corners[1:] + corners[:1]):
                    line(side, a, b, item.GetWidth())
            else:
                rect(side, item.GetBoundingBox())
        else:
            raise SystemExit(f"silk item {item.GetClass()} is not accounted for")

    for item in board.GetDrawings():
        add(item)
    for fp in sorted(board.Footprints(), key=lambda f: f.GetReference()):
        add(fp.Reference())
        for item in fp.GraphicalItems():
            if isinstance(item, pcbnew.PCB_TEXT):
                add(item)
    return out


def dump_pads(board: pcbnew.BOARD, path: Path) -> list[dict]:
    """Every pad, every SMD part's courtyard and every piece of silk, tab
    frame, for the router: where copper already is and which net each
    piece of it belongs to, and where no via may stand.  Returns the pads."""
    pads = []
    for fp in board.Footprints():
        for pad in fp.Pads():
            x, y = tab(pad.GetPosition())
            size = pad.GetSize()
            layers = [s for s, layer in (("F", pcbnew.F_Cu), ("B", pcbnew.B_Cu)) if pad.IsOnLayer(layer)]
            round_ = pad.GetShape(pcbnew.F_Cu) in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL) and size.x == size.y
            pads.append({"ref": fp.GetReference(), "pad": pad.GetNumber(), "net": pad.GetNetname(),
                         "x": x, "y": y, "sx": round(pcbnew.ToMM(size.x), 3), "sy": round(pcbnew.ToMM(size.y), 3),
                         "rot": pad.GetOrientation().AsDegrees() % 180, "layers": layers,
                         "drill": round(pcbnew.ToMM(pad.GetDrillSize().x), 3),
                         "shape": "circle" if round_ else "rect"})
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                # A mounting hole: its courtyard is the standoff's land,
                # which copper stays out of (copper.pad_box).
                (circle,) = [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd
                             and g.GetShape() == pcbnew.SHAPE_T_CIRCLE]
                pads[-1]["land"] = round(2 * pcbnew.ToMM(circle.GetRadius()), 3)
    courtyards = []
    for fp in board.Footprints():
        if fp.GetAttributes() & pcbnew.FP_SMD:
            layer = pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd
            bb = fp.GetCourtyard(layer).BBox()
            x0, y1 = tab(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop()))
            x1, y0 = tab(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom()))
            courtyards.append({"ref": fp.GetReference(), "side": "B" if fp.IsFlipped() else "F",
                               "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"outline": OUTLINE, "pads": pads, "courtyards": courtyards,
                                "silk": silk_of(board)}, indent=1) + "\n")
    return pads


def add_routes(board: pcbnew.BOARD, routes: dict, nets: dict[str, pcbnew.NETINFO_ITEM], pads: list[dict],
               silk: list[dict]) -> tuple[int, int]:
    """The tracks and vias routes.json holds, each on its net: every
    corner of a track cut to two 45-degree bends (copper.chamfer), every
    segment its net's one width (copper.width_of).  A segment that is
    not clear of the pads and the edge at that width, or a via under the
    silk, is the router's mistake and stops the build."""
    layer = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
    boxes = [copper.pad_box(p) for p in pads]
    edge_of = lambda p: copper.edge_distance(p[0], p[1], OUTLINE)  # noqa: E731
    segments = 0
    ends = copper.joints(routes["tracks"])
    for track in routes["tracks"]:
        net, side = track["net"], track["layer"]
        width = copper.width_of(net)
        for piece in copper.pieces(track["points"], routes["vias"], boxes, net, ends.get(net, ())):
            points = copper.chamfer(piece,
                                    lambda a, b: copper.segment_clear(net, a, b, width, boxes, edge_of, side),
                                    copper.via_ends(piece, routes["vias"], boxes, net))
            for pa, pb in zip(points, points[1:]):
                if not copper.segment_clear(net, pa, pb, width, boxes, edge_of, side):
                    raise SystemExit(f"{net} on {side} from {pa} to {pb} is not clear at {width} mm: route again")
                a, b = at(*pa), at(*pb)
                seg = pcbnew.PCB_TRACK(board)
                seg.SetStart(a)
                seg.SetEnd(b)
                seg.SetWidth(pcbnew.FromMM(width))
                seg.SetLayer(layer[track["layer"]])
                seg.SetNet(nets[track["net"]])
                board.Add(seg)
                segments += 1
    for via in routes["vias"]:
        if not copper.silk_clear((via["x"], via["y"]), silk):
            raise SystemExit(f"the via of {via['net']} at ({via['x']}, {via['y']}) is under the silk: route again")
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(at(via["x"], via["y"]))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetWidth(pcbnew.FromMM(via["size"]))
        v.SetDrill(pcbnew.FromMM(via["drill"]))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(nets[via["net"]])
        board.Add(v)
    return segments, len(routes["vias"])


def build(netlist: Path, pcb: Path, pads: Path, routes: Path, pads_only: bool = False) -> None:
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
    pad_list = dump_pads(board, pads)
    if pads_only:
        print(f"wrote {pads}: {len(pad_list)} pads")
        return
    routed = ""
    if routes.exists():
        segments, vias = add_routes(board, json.loads(routes.read_text()), nets, pad_list,
                                    json.loads(pads.read_text())["silk"])
        routed = f", {segments} track segments, {vias} vias"

    merge_plug_silk(board)      # after the router's list of the silk, which is of the labels as texts
    pcbnew.SaveBoard(str(pcb), board)
    # The local settings (open layers, last view) are the user's, not the
    # board's.
    pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)
    print(f"wrote {pcb}: {len(parts)} parts, {len(nets)} nets{routed}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--netlist", type=Path, default=ROOT / "tmp/netlist.net")
    ap.add_argument("--out", type=Path, default=ROOT / f"{NAME}.kicad_pcb")
    ap.add_argument("--pads", type=Path, default=ROOT / "tmp/pads.json", help="written, for the router")
    ap.add_argument("--routes", type=Path, default=ROOT / "routes.json", help="read if it exists")
    ap.add_argument("--pads-only", action="store_true",
                    help="place the parts and the silk, write --pads for the router and stop: no board")
    args = ap.parse_args()
    if args.pads_only:
        # NewBoard writes an empty board at the path it is given, at
        # once: not over the real one.
        args.out = ROOT / "tmp/pads-only.kicad_pcb"
    build(args.netlist, args.out, args.pads, args.routes, args.pads_only)
    if args.pads_only:
        for stale in (args.out, args.out.with_suffix(".kicad_pro"), args.out.with_suffix(".kicad_prl")):
            stale.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
