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
front where the socket's ID_SD and ID_SC pins would be labelled.

Every footprint carries its schematic symbol's uuid as its path and every
pad its net, both read from the netlist kicad-cli exported from the
schematic (tmp/netlist.net), so KiCad's schematic parity check holds.
The tracks and vias come from routes.json, which scripts/route_pcb.py
solves from the pads this script dumps to tmp/pads.json; without it the
board is placed but unrouted.  The routes are drawn with 45-degree
corners, the power nets wide where the pads beside them allow, and the
via of scripts/copper.py.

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
#: x' + FX, KiCad y = FY - y'.  The Pi's header pin 1 is at (57.28, 27.04).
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

PLACE = {
    # Flipped left-right and turned 90 puts pad 2 towards the plugs and
    # pad 39 towards x' 0, as on the Pi.
    "J1": Placement(57.28, 27.04, 90, flip=True),
    "J2": Placement(PLUG_X[0], PLUG_ROW12_Y, -90),
    "J3": Placement(PLUG_X[1], PLUG_ROW12_Y, -90),
    "J4": Placement(PLUG_X[2], PLUG_ROW12_Y, -90),
    "H1": Placement(4.15, 25.81, 0),
    "H2": Placement(62.15, 25.81, 0),
    # The VCC jumpers stand in the plug rows like one more plug column,
    # on the VCC side of each plug (its pads 6 and 12, at the right seen
    # from above): pin 1 (the plug's VCC) in the inner row, level with
    # the plug's pins 7-12, pin 2 (3V3) in the outer, nearest the plug
    # edge, on the routing grid (see route_pcb.py: x' 1.44 +
    # 1.27 c, y' 5.40 + 1.27 r), three columns after the field so the
    # courtyards clear, out of the channel between the socket and the plugs.
    "JP1": Placement(GX(13), GY(0), 0),
    "JP2": Placement(GX(31), GY(0), 0),
    "JP3": Placement(GX(49), GY(0), 0),
    # The ID EEPROM on the back just below the socket's body, its pins
    # along the rows: 5-8 (SDA, SCL, WP, VCC) in the row nearest the
    # socket at columns 20 to 23, two columns right of the ID_SD and
    # ID_SC pins (27 and 28, column 18) whose place on the front the
    # write-protect jumper takes, 1-4 (GND) in the lower row.  Below
    # the chip its pull-ups, pad 2 (the signal) up and pad 1 (3V3)
    # down, two columns apart as 0603 courtyards need.  The
    # write-protect jumper on the front in the socket's
    # label bands under pins 27 and 28: pin 1 (WP) below, pin 2 (GND)
    # above, nearest the socket.
    "U1": Placement(GX(21.5), GY(10.05), 90, flip=True),
    "R1": Placement(GX(20), GY(5.8), 90, flip=True),
    "R2": Placement(GX(22), GY(5.8), 90, flip=True),
    "R3": Placement(GX(24), GY(5.8), 90, flip=True),
    "JP4": Placement(GX(18), GY(11), 180),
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
        ref.SetTextAngleDegrees(angle)        # absolute, not the footprint's
    if part.ref in labels.HIDDEN_REFS:
        # The holes' references would sit over the edge and say nothing
        # a hole needs said; the passives' have no room in the cluster.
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
        item.SetTextThickness(pcbnew.FromMM(labels.TITLE_STROKE if h == labels.TITLE_SIZE
                                            else labels.SMALL_STROKE))
        item.SetTextAngle(pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T))
        item.SetHorizJustify(JUSTIFY[justify])
        item.SetPosition(at(x, y))
        kind = labels.rail_kind(text) if size == labels.RAIL_SIZE else None
        if kind == "gnd":
            item.SetIsKnockout(True)
        board.Add(item)
        if kind == "vcc":
            bb = item.GetBoundingBox()
            m = pcbnew.FromMM(labels.RAIL_BOX_MARGIN)
            box = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
            box.SetStart(pcbnew.VECTOR2I(bb.GetLeft() - m, bb.GetTop() - m))
            box.SetEnd(pcbnew.VECTOR2I(bb.GetRight() + m, bb.GetBottom() + m))
            box.SetLayer(item.GetLayer())
            box.SetWidth(pcbnew.FromMM(labels.SMALL_STROKE))
            board.Add(box)


def tab(pos: pcbnew.VECTOR2I) -> tuple[float, float]:
    """KiCad's nanometres back to the tab frame."""
    return (round(pcbnew.ToMM(pos.x) - FX, 3), round(FY - pcbnew.ToMM(pos.y), 3))


def dump_pads(board: pcbnew.BOARD, path: Path) -> list[dict]:
    """Every pad and every SMD part's courtyard, tab frame, for the router:
    where copper already is and which net each piece of it belongs to.
    Returns the pads."""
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
    path.write_text(json.dumps({"outline": OUTLINE, "pads": pads, "courtyards": courtyards}, indent=1) + "\n")
    return pads


def add_routes(board: pcbnew.BOARD, routes: dict, nets: dict[str, pcbnew.NETINFO_ITEM], pads: list[dict]) -> tuple[int, int]:
    """The tracks and vias routes.json holds, each on its net: every
    corner of a track cut to two 45-degree bends (copper.chamfer), each
    segment as wide as copper.segment_width allows it beside the pads on
    its own layer."""
    layer = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
    boxes = [copper.pad_box(p) for p in pads]
    edge_of = lambda p: copper.edge_distance(p[0], p[1], OUTLINE)  # noqa: E731
    segments = 0
    for track in routes["tracks"]:
        net, side = track["net"], track["layer"]
        points = copper.chamfer(track["points"],
                                lambda a, b: copper.segment_clear(net, a, b, copper.TRACK, boxes, edge_of, side))
        for pa, pb in zip(points, points[1:]):
            a, b = at(*pa), at(*pb)
            seg = pcbnew.PCB_TRACK(board)
            seg.SetStart(a)
            seg.SetEnd(b)
            seg.SetWidth(pcbnew.FromMM(copper.segment_width(net, pa, pb, boxes, edge_of, side)))
            seg.SetLayer(layer[track["layer"]])
            seg.SetNet(nets[track["net"]])
            board.Add(seg)
            segments += 1
    for via in routes["vias"]:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(at(via["x"], via["y"]))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetWidth(pcbnew.FromMM(via["size"]))
        v.SetDrill(pcbnew.FromMM(via["drill"]))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(nets[via["net"]])
        board.Add(v)
    return segments, len(routes["vias"])


def build(netlist: Path, pcb: Path, pads: Path, routes: Path) -> None:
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
    routed = ""
    if routes.exists():
        segments, vias = add_routes(board, json.loads(routes.read_text()), nets, pad_list)
        routed = f", {segments} track segments, {vias} vias"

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
    args = ap.parse_args()
    build(args.netlist, args.out, args.pads, args.routes)


if __name__ == "__main__":
    main()
