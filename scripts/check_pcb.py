#!/usr/bin/env python3
"""Prove rpi-pmod-adapter.kicad_pcb is what it was meant to be.

scripts/make_pcb.py builds the board with KiCad's own Python; this reads
the .kicad_pcb text it wrote, on the host, without pcbnew, so the check
does not lean on the code that made the board.  It asserts the geometry
itself: the outline corner by corner with its arcs (the HAT's 65 mm by
29.5, R2), the Pi socket's pads 1, 2 and 39 where the Pi's pins are (a
flipped footprint can mirror pad 2 to the wrong side of pad 1 and still
look right from above), the plugs' twelve pads each on the Pmod pad
field, the two holes on the Pi's MT4 and MT3, every part under the board (the plugs drawn from the front, the rest
flipped onto the back), every pad's net the schematic's (from the
netlist kicad-cli exported), every footprint carrying its symbol's uuid,
the eight parts the schematic adds each at its place, the EEPROM and
its pull-ups on the back below the socket's body, the write-protect
jumper on the back below them and each VCC jumper on the back on
its plug's VCC side,
every pad 0.5 mm in from the edge and every courtyard on the board (the
plugs' excepted, they overhang the plug edge by design), no two
courtyards on one side overlapping, the title block and every hole's
and pad's label, the rails' labels marked out, the version text, the
copper: none in the 6.2 mm land round either hole, where the standoff
sits; exactly the segments routes.json's tracks draw as with their
corners cut to 45 degrees, every net one width from end to end (the
power nets' wider than the signals', scripts/copper.py) and clear of
the pads and the edge at it, each on a copper layer with its net, no
copper between two of the socket's pads of one net (the Pi joins its
own pins), every via the copper.py size on the routing grid, all of it
0.5 mm in from the edge, and as many vias as routes.json holds; the committed board byte for byte
equal to a fresh one; the project's silk clearance rules still in place
(min_silk_clearance and rpi-pmod-adapter.kicad_dru: silk clear of the
pads, the vias, the edge and other silk); and KiCad's DRC report with
0 parity issues and no finding but the connections the Pi makes, every
other one routed, and what it says of the 5V pins' missing back pads
(DRC_ACCEPTED), each kind as many times as the board has it.

Run: scripts/kicad10.sh pcb-check
     (which writes tmp/drc.txt, tmp/netlist.net and tmp/regen.kicad_pcb first)
"""

from __future__ import annotations

import fnmatch
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import copper
import labels as silk
import pinmap
import sexp
from sexp import find, find_all

ROOT = Path(__file__).resolve().parent.parent
NAME = "rpi-pmod-adapter"
PCB = ROOT / f"{NAME}.kicad_pcb"
REGEN = ROOT / "tmp/regen.kicad_pcb"
NETLIST = ROOT / "tmp/netlist.net"
DRC_REPORT = ROOT / "tmp/drc.txt"

#: Tab frame: x' along the header, y' up from the plug edge; KiCad's y
#: runs down.  Pin 1 of the Pi's header is at (57.32, 26.99).
FX, FY = 78.6, 73.1
TOL = 0.01

#: The outline, counter-clockwise, (x', y', corner radius).
OUTLINE = [(0.0, 0, 1.5), (65.65, 0, 1.5), (65.65, 29.5, 1.5), (0.0, 29.5, 1.5)]
SOCKET = ("Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical", "B.Cu")
PLUG = ("rpi-pmod-adapter:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER_HostNumbered", "F.Cu")
#: The Pi's pins 1, 2 and 39, where the socket's pads of those numbers sit.
SOCKET_PADS = {"1": (57.32, 26.99), "2": (57.32, 24.45), "39": (9.06, 26.99)}
#: The plug pad fields, one per plug: six columns 2.54 apart by the rows
#: 2.86 and 5.40, the fields HOST_PITCH apart as the hosts they go into.
PLUG_FIELDS = {
    ref: {(round(x0 + 2.54 * i, 2), y) for i in range(6) for y in (2.86, 5.40)}
    for ref, x0 in (("J2", 1.44), ("J3", 24.30), ("J4", 47.16))
}
#: Each plug's pads: 1 to 6 along the outer row from the left end of
#: its field, 7 to 12 along the inner, as the host's pins run seen from
#: above (Pmod Interface Specification 1.3.1, figures 2 and 5).
PLUG_PADS = {
    ref: {str(n): (round(x0 + 2.54 * ((n - 1) % 6), 2), 2.86 if n <= 6 else 5.40) for n in range(1, 13)}
    for ref, x0 in (("J2", 1.44), ("J3", 24.30), ("J4", 47.16))
}
PLUG_PIN1_X = {"J2": 1.44, "J3": 24.30, "J4": 47.16}
#: Pmod Interface Specification 1.3.1, section 4: host ports along a
#: board edge "are spaced 0.9” center-to-center", and "Peripheral
#: modules with multiple male connectors must also have them spaced on
#: 0.9” centers for direct connection to a host".
HOST_PITCH = 22.86
PLUG_END_X = {ref: round(x0 + 2.54 * 5, 2) for ref, x0 in PLUG_PIN1_X.items()}
HOLES = {"H1": (4.19, 25.76), "H2": (62.19, 25.76)}
#: The routing grid: column c at x' 1.44 + 1.27 c, row r at y' 5.40 + 1.27 r.
GRID_X0, GRID_Y0, GRID = 1.44, 5.40, 1.27
#: The parts the schematic adds, each its footprint origin in the tab
#: frame and its angle: a VCC jumper standing in the plug rows right of
#: each plug (its VCC side); the ID EEPROM on the back just below the
#: socket's body, its pull-ups right of it, and WP's jumper on the
#: back below them, between two plugs' titles.
PLACED = {
    "JP1": (17.95, 5.40, 180), "JP2": (40.81, 5.40, 180), "JP3": (63.67, 5.40, 180),
    "U1": (24.30, 17.465, 0),
    "R1": (31.095, 20.64, 180), "R2": (31.095, 18.10, 180), "R3": (31.095, 15.56, 180),
    "JP4": (20.49, 11.75, 90),
}
BACK = ("J1", "U1", "R1", "R2", "R3", "JP1", "JP2", "JP3", "JP4")
#: Where the EEPROM cluster sits: under the socket's middle, from above
#: the plugs' courtyards to the socket's body on the back and the pads
#: on the front.
CLUSTER = (16.0, 32.8, 9.7, 23.8)     # from the write-protect jumper, left of the middle plug's frame, to the pull-ups
GAPS = {"JP1": (PLUG_END_X["J2"], 24.30), "JP2": (PLUG_END_X["J3"], 47.16), "JP3": (PLUG_END_X["J4"], 65.65)}  # the pad field edges and the board's end
GAP_TOP = 7.24      # the plugs' courtyards reach up to here; the jumpers stay below
ROUTES = ROOT / "routes.json"
HOLE = f"{NAME}:MountingHole_2.75mm_M2.5_Land6.2"
HOLE_DRILL = 2.75
#: The standoff's land round each hole, the HAT specification's 6.2 mm:
#: no track or via in it, on either layer.
HOLE_LAND = 6.2
#: Copper this far in from the edge.  The plugs hang over the plug edge
#: (y' 0) by design, so there their pads and courtyards are exempt; at
#: the board's other edges their pads are held to the clearance like
#: any other, and their courtyards may leave the board by no more than
#: the courtyard's own margin round the body, COURTYARD_OUT (J2's
#: courtyard crosses the left edge by 0.36, its body stays inside).
EDGE_CLEARANCE = 0.5
OVERHANGS = ("J2", "J3", "J4")
PLUG_EDGE_Y = 0.0
COURTYARD_OUT = 0.5
TITLE_BLOCK = {"title": "RPi Pmod adapter", "rev": "v0", "date": "2026-12-21", "company": f"mithro/{NAME}"}
THICKNESS = 1.6
SILK = "RPi Pmod adapter v0"
#: What each socket hole's label says, from the pin map on its own: the
#: Tiny Tapeout signal and the BCM GPIO, or the rail.
SIGNAL = {"ui_in": "ui", "uo_out": "uo", "uio": "io"}
SOCKET_PIN1, SOCKET_ROWS, PITCH = (57.32, 26.99), (26.99, 24.45), 2.54
#: The label bands below the socket (even pins nearer), the plug label
#: lines (pins 1-6 below their row, 7-12 above theirs), tab frame.
BANDS = {0: 22.3, 1: 19.7}
PLUG_LINES = (1.08, 7.18)
#: The VCC jumpers' x'; "VCC" above pin 1 and "3V3" below pin 2.
JUMPERS = {"JP1": 17.95, "JP2": 40.81, "JP3": 63.67}
JUMPER_LABEL_Y = (7.53, 0.78)
JP4_X, JP4_LABEL_Y, JP4_PINS = 20.49, 13.98, ()
FRONT_TEXTS = {"${GIT_DESCRIBE}": (57.0, 15.0)}
#: The front's silk reads with the plug edge up, as a Tiny Tapeout
#: demoboard's does with the plugs in its hosts: every front label is
#: turned this much from the angle its place would give it.
FRONT_TURN = 180
#: A plug's title as the demoboard draws a host's (labels.py): the
#: bank's word knocked out, the bank's name, their sizes (width, height),
#: and the band of y' each stands in, between the pad labels and the
#: frame's far side.
PLUG_TITLES = {"ui_in": "INPUT", "uio": "BIDIR", "uo_out": "OUTPUT"}
#: How many closed counters each capital has.  A title is cut out of
#: its block, so the silk left inside a letter is a piece of its own:
#: a title is known by how many such pieces its block holds (INPUT 1,
#: OUTPUT 2, BIDIR 4), which tells the three apart without drawing
#: the letters here.
COUNTERS = {"A": 1, "B": 2, "D": 1, "O": 1, "P": 1, "Q": 1, "R": 1}
#: The parts not fitted at assembly (the schematic's do-not-populate):
#: the jumpers, and nothing else.
DNP = ("JP1", "JP2", "JP3", "JP4")
PLUG_TITLE_SIZE, PLUG_BANK_SIZE = (2.3, 2.0), (1.4, 1.2)
PLUG_BANK_BAND, PLUG_TITLE_BAND = (8.0, 9.9), (9.7, 13.0)
FRAME_OUT = (0.9, 1.3)      # the frame's legs outside pad 1's column and pad 6's
FRAME_LEGS = (8.1, 6.6)     # where the legs end: pad 1's, above its row's labels, and pad 6's
GND_BAR = (2.6, 1.55, 6.71)  # the bar behind a plug's GND pads: width, and its y' at each end
BACK_TEXTS = {SILK: (44.0, 15.0), "ID EEPROM": (26.0, 11.0)}
#: DRC findings the board accepts, each kind only when every item line of
#: the items of the finding, joined by " | ", match.
DRC_ACCEPTED: dict[str, re.Pattern] = {
    # The socket's two 5V pins have no pad on the back (make_pcb.py's
    # NO_BACK_PAD), which KiCad calls questionable, on the back and on
    # the inner layers the board has none of, and a footprint unlike
    # its library's.
    "padstack": re.compile(r"^PTH pad (2|4) \[unconnected-\(J1-5V-Pad\1\)\] of J1$"),
    "lib_footprint_mismatch": re.compile(r"^Footprint J1$"),
}
#: How many of each, no more and no fewer.
DRC_ACCEPTED_COUNT = {"padstack": 4, "lib_footprint_mismatch": 1}
#: The silk's clearance, mm: from every pad, the edge and other silk
#: (the project's min_silk_clearance and the rule file's pad rule), and
#: a via's from the silk's lettering (the rule file's via rule).  DRC enforces them;
#: test_silk_rules holds the rules themselves in place.
SILK_CLEARANCE, SILK_VIA = 0.15, 0.1
PROJECT = ROOT / f"{NAME}.kicad_pro"
RULES = ROOT / f"{NAME}.kicad_dru"
COPPER = re.compile(r'^[FB]\.Cu$|^In\d+\.Cu$|^\*\.Cu$')


def fail(msg: str) -> None:
    raise SystemExit(f"FAIL {msg}")


# ---------------------------------------------------------------------------
# the s-expressions, as sexp.py reads them: strings are str, numbers are
# int or _Num (a float), bare tokens are Sym
# ---------------------------------------------------------------------------

def children(node, head: str) -> list:
    return find_all(node, head)


def child(node, head: str):
    return find(node, head)


def nums(node) -> list[float]:
    return [float(v) for v in node[1:] if not isinstance(v, (sexp.Sym, str))] if node else []


def text(v) -> str:
    return str(v)


def layer(node) -> str:
    return text(child(node, "layer")[1])


def tab(kx: float, ky: float) -> tuple[float, float]:
    """KiCad millimetres to the tab frame."""
    return kx - FX, FY - ky


def close(a, b) -> bool:
    return math.dist(a, b) <= TOL


# ---------------------------------------------------------------------------
# footprints: KiCad keeps a footprint's pads and graphics in its own frame,
# already mirrored if it was flipped; the board position is the footprint's
# origin plus that point turned by the footprint's angle (KiCad's angles
# run anticlockwise on screen, with y down).
# ---------------------------------------------------------------------------

class Footprint:
    def __init__(self, node):
        self.node = node
        self.lib = text(node[1])
        self.layer = layer(node)
        at = nums(child(node, "at"))
        self.x, self.y = at[0], at[1]
        self.angle = at[2] if len(at) > 2 else 0.0
        props = {text(p[1]): text(p[2]) for p in children(node, "property") if len(p) > 2}
        self.ref = props["Reference"]
        ref = next(p for p in children(node, "property") if text(p[1]) == "Reference")
        #: The reference text's position, tab frame, or None when hidden.
        self.ref_at = None if child(ref, "hide") and text(child(ref, "hide")[1]) == "yes" \
            else self.place(*nums(child(ref, "at"))[:2])
        #: The reference text's angle as the file has it (absolute, so
        #: the same as drawn whatever the footprint's angle).
        self.ref_angle = (nums(child(ref, "at")) + [0])[2]
        self.value = props.get("Value", "")
        self.path = text(child(node, "path")[1]) if child(node, "path") else ""

    def place(self, lx: float, ly: float) -> tuple[float, float]:
        """A point in the footprint's frame to the tab frame."""
        a = math.radians(self.angle)
        kx = self.x + lx * math.cos(a) + ly * math.sin(a)
        ky = self.y - lx * math.sin(a) + ly * math.cos(a)
        return tab(kx, ky)

    def pads(self) -> list:
        return children(self.node, "pad")

    def pad_centre(self, pad) -> tuple[float, float]:
        return self.place(*nums(child(pad, "at"))[:2])

    def drawing(self, match) -> list:
        """The footprint's lines and circles on the layers match accepts."""
        return [g for g in self.node if isinstance(g, list) and g
                and g[0] in (sexp.Sym(h) for h in ("fp_line", "fp_circle", "fp_rect", "fp_poly", "fp_arc"))
                and child(g, "layer") and match(layer(g))]


def footprints(board) -> dict[str, Footprint]:
    out = {}
    for node in children(board, "footprint"):
        fp = Footprint(node)
        if fp.ref in out:
            fail(f"two footprints are {fp.ref}")
        out[fp.ref] = fp
    return out


# ---------------------------------------------------------------------------
# outline geometry
# ---------------------------------------------------------------------------

def circle_through(a, b, c) -> tuple[tuple[float, float], float]:
    (ax, ay), (bx, by), (cx, cy) = a, b, c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        fail(f"arc {a} {b} {c} is straight")
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay)
          + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx)
          + (cx * cx + cy * cy) * (bx - ax)) / d
    return (ux, uy), math.dist((ux, uy), a)


def arc_points(start, mid, end, step=math.radians(1)) -> list[tuple[float, float]]:
    """An arc from start through mid to end, as points a degree apart."""
    c, r = circle_through(start, mid, end)
    a0, am, a1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (start, mid, end))
    sweep = (a1 - a0) % math.tau
    if (am - a0) % math.tau > sweep:          # mid not on the anticlockwise way
        sweep -= math.tau
    n = max(2, math.ceil(abs(sweep) / step))
    return [(c[0] + r * math.cos(a0 + sweep * i / n), c[1] + r * math.sin(a0 + sweep * i / n))
            for i in range(n + 1)]


def edges(board) -> tuple[list, list]:
    """The Edge.Cuts lines and arcs, tab frame: [(start, end)], [(start, mid, end)]."""
    lines, arcs = [], []
    for node in board:
        if not (isinstance(node, list) and node and isinstance(node[0], sexp.Sym)
                and node[0].name.startswith("gr_") and child(node, "layer") and layer(node) == "Edge.Cuts"):
            continue
        pts = {k: tab(*nums(child(node, k))) for k in ("start", "mid", "end") if child(node, k)}
        if node[0].name == "gr_line":
            lines.append((pts["start"], pts["end"]))
        elif node[0].name == "gr_arc":
            arcs.append((pts["start"], pts["mid"], pts["end"]))
        else:
            fail(f"Edge.Cuts has a {node[0].name}")
    return lines, arcs


def outline_chain(board) -> list[tuple[float, float]]:
    """The Edge.Cuts pieces joined end to end into one closed polyline."""
    lines, arcs = edges(board)
    pieces = [[a, b] for a, b in lines] + [arc_points(*a) for a in arcs]
    chain = pieces.pop(0)
    while pieces:
        for i, piece in enumerate(pieces):
            if close(piece[0], chain[-1]):
                chain.extend(piece[1:])
            elif close(piece[-1], chain[-1]):
                chain.extend(reversed(piece[:-1]))
            else:
                continue
            pieces.pop(i)
            break
        else:
            fail("the outline does not join up")
    if not close(chain[0], chain[-1]):
        fail("the outline is not closed")
    return chain


def inside(poly, p) -> bool:
    x, y = p
    hit = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def point_segment(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def edge_distance(chain, p) -> float:
    return min(point_segment(p, a, b) for a, b in zip(chain, chain[1:]))


# ---------------------------------------------------------------------------
# the tests
# ---------------------------------------------------------------------------

def test_outline(board):
    """Each corner's arc tangent to its two sides, at its radius, the right
    way round, and a straight line between consecutive corners' arcs."""
    want = OUTLINE
    lines, arcs = edges(board)
    n = len(want)
    if len(lines) != n or len(arcs) != n:
        fail(f"Edge.Cuts has {len(lines)} lines and {len(arcs)} arcs, not {n} and {n}")
    tangents = []
    for i, (vx, vy, r) in enumerate(want):
        v = (vx, vy)
        ends = []
        for j in (i - 1, (i + 1) % n):
            q = want[j][:2]
            length = math.dist(v, q)
            ends.append((vx + r * (q[0] - vx) / length, vy + r * (q[1] - vy) / length))
        tangents.append(ends)
    chamfered = [p for t1, t2 in tangents for p in (t1, t2)]
    for i, (vx, vy, r) in enumerate(want):
        t1, t2 = tangents[i]
        arc = next((a for a in arcs if (close(a[0], t1) and close(a[2], t2))
                    or (close(a[0], t2) and close(a[2], t1))), None)
        if arc is None:
            fail(f"no arc from {t1} to {t2} at corner ({vx}, {vy})")
        c, radius = circle_through(*arc)
        if abs(radius - r) > TOL:
            fail(f"corner ({vx}, {vy}) has radius {radius:.3f}, not {r}")
        for t, side_end in ((t1, want[i - 1][:2]), (t2, want[(i + 1) % n][:2])):
            dx, dy = side_end[0] - vx, side_end[1] - vy
            along = ((c[0] - t[0]) * dx + (c[1] - t[1]) * dy) / math.hypot(dx, dy)
            if abs(along) > TOL:
                fail(f"the arc at ({vx}, {vy}) is not tangent to the side to {side_end}")
        (px, py), (nx, ny) = want[i - 1][:2], want[(i + 1) % n][:2]
        convex = (vx - px) * (ny - vy) - (vy - py) * (nx - vx) > 0
        out = not inside(chamfered, arc[1])
        if out != convex:
            fail(f"the arc at ({vx}, {vy}) bends the wrong way (mid-point {arc[1][0]:.3f}, {arc[1][1]:.3f})")
        a, b = t2, tangents[(i + 1) % n][0]
        if not any((close(p, a) and close(q, b)) or (close(p, b) and close(q, a)) for p, q in lines):
            fail(f"no edge line from {a} to {b}")


def _k(p):
    return (round(p[0], 2), round(p[1], 2))


def test_socket(fps):
    lib, side = SOCKET
    fp = fps.get("J1")
    if fp is None or fp.lib != lib or fp.layer != side:
        fail(f"J1 is {fp and (fp.lib, fp.layer)}, not {(lib, side)}")
    for number, want in SOCKET_PADS.items():
        holes = [fp.pad_centre(p) for p in fp.pads() if text(p[1]) == number and text(p[2]) == "thru_hole"]
        if len(holes) != 1 or not close(holes[0], want):
            fail(f"J1 pad {number} is at {holes}, not {want}")
    # The 5V pins, which join nothing, have copper on the front only,
    # where the socket is soldered: 3V3 passes pin 2 on the back.
    for pad in fp.pads():
        if text(pad[2]) != "thru_hole":
            continue
        stack = child(pad, "padstack")
        back = [nums(child(l, "size")) for l in children(stack, "layer") if text(l[1]) == "B.Cu"] if stack else []
        want = [nums(child(pad, "drill"))[:1] * 2] if text(pad[1]) in ("2", "4") else []
        if back != want:
            fail(f"J1 pad {text(pad[1])} has a back pad of its own of {back}, not {want}")


def test_plugs(fps):
    lib, side = PLUG
    for ref, field in PLUG_FIELDS.items():
        fp = fps.get(ref)
        if fp is None or fp.lib != lib or fp.layer != side:
            fail(f"{ref} is {fp and (fp.lib, fp.layer)}, not {(lib, side)}")
        # A model the image cannot resolve renders as bare pads.
        models = [text(m[1]) for m in children(fp.node, "model")]
        if not models or not all(m.startswith("${KICAD10_3DMODEL_DIR}/") and m.endswith(".step") for m in models):
            fail(f"{ref}'s 3D model is {models}, not a KiCad 10 STEP")
        got = sorted(fp.pad_centre(p) for p in fp.pads())
        want = sorted(field)
        if len(got) != 12 or not all(close(g, w) for g, w in zip(got, want)):
            fail(f"{ref}'s pads are at {[_k(g) for g in got]}, not {want}")
        # Which pad is where: the plug is numbered as the host's pins run.
        for pad in fp.pads():
            number = text(pad[1])
            if number not in PLUG_PADS[ref] or not close(fp.pad_centre(pad), PLUG_PADS[ref][number]):
                fail(f"{ref} pad {number} is at {_k(fp.pad_centre(pad))}, not {PLUG_PADS[ref].get(number)}")
    # The plugs HOST_PITCH apart, read off the board's own pads: the
    # specification's spacing of the host ports they go into together.
    pin1 = {}
    for ref in PLUG_FIELDS:
        fp = fps.get(ref)
        for pad in (fp.pads() if fp else ()):
            if text(pad[1]) == "1":
                pin1[ref] = fp.pad_centre(pad)[0]
    xs = [pin1[ref] for ref in sorted(pin1, key=pin1.get)]
    for a, b in zip(xs, xs[1:]):
        if abs((b - a) - HOST_PITCH) > 0.01:
            fail(f"plugs' pin 1 are {b - a:.2f} apart, not the host ports' {HOST_PITCH}")


def test_holes(fps):
    for ref, want in HOLES.items():
        fp = fps.get(ref)
        if fp is None or fp.lib != HOLE:
            fail(f"{ref} is {fp and fp.lib}, not {HOLE}")
        pads = fp.pads()
        drills = [nums(child(p, "drill"))[0] for p in pads]
        if len(pads) != 1 or not close(fp.pad_centre(pads[0]), want) or drills != [HOLE_DRILL]:
            fail(f"{ref}'s hole is {[fp.pad_centre(p) for p in pads]} drill {drills}, not {want} drill {HOLE_DRILL}")


def read_netlist(path: Path):
    """(ref -> (value, footprint, uuid), (ref, pad) -> net name, unrouted count)."""
    doc = sexp.parse(path.read_text())
    parts, nets, unrouted = {}, {}, 0
    for comp in children(child(doc, "components"), "comp"):
        parts[text(child(comp, "ref")[1])] = (text(child(comp, "value")[1]), text(child(comp, "footprint")[1]),
                                              text(child(comp, "tstamps")[1]))
    for net in children(child(doc, "nets"), "net"):
        name = text(child(net, "name")[1])
        nodes = children(net, "node")
        unrouted += max(0, len(nodes) - 1)
        for node in nodes:
            nets[(text(child(node, "ref")[1]), text(child(node, "pin")[1]))] = name
    return parts, nets, unrouted


def test_dnp(fps):
    """Exactly the parts in DNP are marked do-not-populate on the board
    (which is what bom.csv and positions.csv are written from)."""
    marked = sorted(ref for ref, fp in fps.items()
                    if child(fp.node, "attr") and "dnp" in [text(a) for a in child(fp.node, "attr")[1:]])
    if marked != sorted(DNP):
        fail(f"do-not-populate is set on {marked}, not on {sorted(DNP)}")


def test_parts(fps, parts, nets):
    """The schematic's parts and no others, each its symbol's footprint and
    value, carrying the symbol's uuid, the socket and the parts in BACK under the
    board, and every pad on the schematic's net."""
    if set(fps) != set(parts):
        fail(f"the footprints are {sorted(fps)}, the schematic's parts {sorted(parts)}")
    for ref, fp in fps.items():
        value, footprint, uuid = parts[ref]
        if fp.lib != footprint or fp.value != value:
            fail(f"{ref} is {fp.lib} {fp.value!r}, the schematic says {footprint} {value!r}")
        if fp.path != "/" + uuid:
            fail(f"{ref}'s path is {fp.path!r}, its symbol's uuid {uuid}")
        if fp.layer != ("B.Cu" if ref in BACK else "F.Cu"):
            fail(f"{ref} is on {fp.layer}")
        for pad in fp.pads():
            number = text(pad[1])
            net = child(pad, "net")
            got = text(net[-1]) if net else ""  # KiCad 10 writes (net "name")
            want = nets.get((ref, number), "")
            if number == "":
                continue  # a hole's land has no number and no net
            if got != want:
                fail(f"{ref} pad {number} is on {got!r}, the schematic says {want!r}")


#: The angle of each reference the layout places: the jumpers' upright
#: beside their vertical bodies, the rest along the board; those on the
#: front turned half a turn with the rest of the front's silk.
REF_ANGLES = {"JP1": 270, "JP2": 270, "JP3": 270, "JP4": 180, "U1": 0, "J2": 0, "J3": 0, "J4": 0}


def test_references(board, fps):
    """Every visible reference designator on the board: a text moved before
    its footprint is placed lands far outside, and no DRC check says so;
    and the ones the layout places at the angle it says, which the
    footprint's own angle must not turn."""
    chain = outline_chain(board)
    for ref, fp in fps.items():
        if fp.ref_at is not None and not inside(chain, fp.ref_at):
            fail(f"{ref}'s reference text is off the board at {_k(fp.ref_at)}")
        if ref in REF_ANGLES and fp.ref_angle != REF_ANGLES[ref]:
            fail(f"{ref}'s reference text is at {fp.ref_angle} deg, not {REF_ANGLES[ref]}")


def test_placed(fps):
    """The schematic's own parts where the layout puts them: at the table's
    origin and angle, each VCC jumper between its plug's pad field and
    the next below the plugs' courtyards, the EEPROM cluster under the
    socket's ID pins."""
    for ref, (x, y, angle) in PLACED.items():
        fp = fps[ref]
        got = tab(fp.x, fp.y)
        if not close(got, (x, y)) or (fp.angle - angle) % 360 != 0:
            fail(f"{ref} is at {_k(got)} angle {fp.angle:g}, not {(x, y)} angle {angle}")
    for ref, box in ((ref, courtyard(fps[ref])) for ref in PLACED):
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        if ref in GAPS:
            lo, hi = GAPS[ref]
            if min(xs) < lo or max(xs) > hi or max(ys) > GAP_TOP:
                fail(f"{ref}'s courtyard x' {min(xs):.2f}..{max(xs):.2f} up to y' {max(ys):.2f} "
                     f"is not in the gap {lo}..{hi} below y' {GAP_TOP}")
        elif min(xs) < CLUSTER[0] or max(xs) > CLUSTER[1] or min(ys) < CLUSTER[2] or max(ys) > CLUSTER[3]:
            fail(f"{ref}'s courtyard x' {min(xs):.2f}..{max(xs):.2f} y' {min(ys):.2f}..{max(ys):.2f} "
                 f"is not in the cluster's place {CLUSTER}")


def on_grid(p) -> bool:
    cx = (p[0] - GRID_X0) / GRID
    ry = (p[1] - GRID_Y0) / GRID
    return abs(cx - round(cx)) < TOL / GRID and abs(ry - round(ry)) < TOL / GRID


def pad_boxes(fps) -> list:
    """Every pad's bounding box, net, shape and copper layers, tab frame,
    as copper.segment_clear wants them; a mounting hole as its land, a
    round obstacle of no net on both layers."""
    boxes = []
    for ref, fp in fps.items():
        if ref in HOLES:
            x, y = HOLES[ref]
            half = HOLE_LAND / 2
            boxes.append((x - half, y - half, x + half, y + half, "", "land", ("F", "B")))
            continue
        for pad in fp.pads():
            corners = pad_outline(fp, pad)
            net = child(pad, "net")
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            size = nums(child(pad, "size"))
            round_ = text(pad[3]) in ("circle", "oval") and size[0] == size[1]
            layers = tuple(side for side in ("F", "B")
                           if any(text(l) in (f"{side}.Cu", "*.Cu") for l in child(pad, "layers")[1:]))
            boxes.append((min(xs), min(ys), max(xs), max(ys), text(net[-1]) if net else "",
                          "circle" if round_ else "rect", layers))
    return boxes


def expected_segments(routes, fps, chain) -> list:
    """The segments routes.json draws as: each track's corners cut
    (copper.chamfer), every piece its net's one width (copper.width_of)
    and clear at it of the other nets' pads on its layer and of the
    edge: (layer, net, width, start, end)."""
    boxes = pad_boxes(fps)
    out = []
    edge_of = lambda p: edge_distance(chain, p)  # noqa: E731
    ends = copper.joints(routes["tracks"])
    for track in routes["tracks"]:
        net, side = track["net"], track["layer"]
        width = copper.width_of(net)
        for piece in copper.pieces(track["points"], routes["vias"], boxes, net, ends.get(net, ())):
            points = copper.chamfer(piece,
                                    lambda a, b: copper.segment_clear(net, a, b, width, boxes, edge_of, side),
                                    copper.via_ends(piece, routes["vias"], boxes, net))
            for a, b in zip(points, points[1:]):
                if not copper.segment_clear(net, a, b, width, boxes, edge_of, side):
                    fail(f"{ROUTES.name}'s {net} on {side} from {_k(a)} to {_k(b)} is not clear at {width} mm")
                out.append((side + ".Cu", net, width, a, b))
    return out


def segments_apart(a, b, c, d) -> float:
    """How far apart two segments are: 0 where they cross."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0
    return min(point_segment(a, c, d), point_segment(b, c, d), point_segment(c, a, b), point_segment(d, a, b))


def test_jogs(routes, fps, chain) -> int:
    """No track shifts sideways twice where once would do.  A track
    drawn diagonal, straight, diagonal again the same way has a jog: the
    two diagonals could be one, with the straight piece before it or
    after.  Either redrawing must be in something's way, a pad, a hole's
    land, the edge, a via or another net's track nearer than the
    clearance, or the jog is one the router should not have left.
    Returns how many jogs stand because something is in the way."""
    boxes = pad_boxes(fps)
    edge_of = lambda p: edge_distance(chain, p)  # noqa: E731
    drawn = expected_segments(routes, fps, chain)
    forced = 0

    def unit(a, b):
        length = math.dist(a, b)
        return ((b[0] - a[0]) / length, (b[1] - a[1]) / length)

    def clear(net, side, w, a, b, own):
        if not copper.segment_clear(net, a, b, w, boxes, edge_of, side[0]):
            return False
        for via in routes["vias"]:
            if via["net"] != net and point_segment((via["x"], via["y"]), a, b) < copper.VIA / 2 + copper.CLEARANCE + w / 2 - TOL:
                return False
        return all(other[1] == net or other[0] != side
                   or segments_apart(a, b, other[3], other[4]) >= copper.CLEARANCE + w / 2 + other[2] / 2 - TOL
                   for other in drawn)

    lines: dict[tuple, list] = {}
    for seg in drawn:
        lines.setdefault((seg[0], seg[1]), []).append(seg)
    pins: dict[str, set] = {}
    for box in boxes:
        pins.setdefault(box[4], set()).add((round((box[0] + box[2]) / 2, 3), round((box[1] + box[3]) / 2, 3)))
    for (side, net), segs in sorted(lines.items()):
        ends: dict[tuple, list] = {}
        for seg in segs:
            for p in (seg[3], seg[4]):
                ends.setdefault((round(p[0], 3), round(p[1], 3)), []).append(seg)
        key = lambda p: (round(p[0], 3), round(p[1], 3))  # noqa: E731
        for mid in segs:
            # mid as the straight piece: one neighbour at each end, both
            # diagonal and pointing the same way along the track.
            for p1, p2 in ((mid[3], mid[4]), (mid[4], mid[3])):
                if key(p1) > key(p2):
                    continue
                before = [s for s in ends[key(p1)] if s is not mid]
                after = [s for s in ends[key(p2)] if s is not mid]
                if len(before) != 1 or len(after) != 1:
                    continue
                if {key(p1), key(p2)} & pins.get(net, set()):
                    continue      # it turns on a pin of its own, where the track is meant to pass
                p0 = before[0][4] if close(before[0][3], p1) else before[0][3]
                p3 = after[0][3] if close(after[0][4], p2) else after[0][4]
                if min(math.dist(p0, p1), math.dist(p1, p2), math.dist(p2, p3)) < 1e-6:
                    continue
                u, v, m = unit(p0, p1), unit(p2, p3), unit(p1, p2)
                if math.dist(u, v) > 1e-3 or math.dist(u, m) < 1e-3:
                    continue
                if min(abs(u[0]), abs(u[1])) < 0.1 or min(abs(m[0]), abs(m[1])) > 0.1:
                    continue      # only diagonal, straight, diagonal
                if math.dist(p1, p2) < copper.STUB_MAX + TOL:
                    fail(f"{net} on {side} has a {math.dist(p1, p2):.3f} mm kink between two diagonals at {_k(p1)}")
                w = mid[2]
                first = (p1[0] + p3[0] - p2[0], p1[1] + p3[1] - p2[1])      # the diagonals, then the straight
                last = (p0[0] + p2[0] - p1[0], p0[1] + p2[1] - p1[1])       # the straight, then the diagonals
                # Where the straight piece lands it must run on into the
                # track's next piece (or the track end there), or the
                # redrawing has a corner the jog did not.
                def runs_on(seg_end, far, direction):
                    more = [s for s in ends[key(seg_end)] if s is not before[0] and s is not after[0]]
                    if not more:
                        return len(ends[key(seg_end)]) == 1
                    if len(more) != 1:
                        return False
                    other = more[0][4] if close(more[0][3], seg_end) else more[0][3]
                    return math.dist(unit(seg_end, other), direction) < 1e-3
                ok = {first: runs_on(p3, None, m), last: runs_on(p0, None, (-m[0], -m[1]))}
                for q in (first, last):
                    if ok[q] and clear(net, side, w, p0, q, None) and clear(net, side, w, q, p3, None):
                        fail(f"{net} on {side} jogs between {_k(p1)} and {_k(p2)}: one diagonal from {_k(p0)} by {_k(q)} to {_k(p3)} is clear")
                forced += 1
    return forced


def test_copper(board, fps, routes):
    """The tracks and vias: exactly the segments routes.json draws as
    (expected_segments), each with its net, every net one width from end
    to end (a power net's copper.POWER_TRACK, a signal's copper.TRACK),
    every via the copper.py size on the routing grid,
    all of it clear of the edge."""
    chain = outline_chain(board)
    for head in ("arc", "zone"):
        if children(board, head):
            fail(f"the board has {len(children(board, head))} {head}(s)")
    for node in board:
        if isinstance(node, list) and node and isinstance(node[0], sexp.Sym) and node[0].name.startswith("gr_") \
                and child(node, "layer") and COPPER.match(layer(node)):
            fail(f"a {node[0].name} on {layer(node)}")
    segments = children(board, "segment")
    vias = children(board, "via")
    if routes is None:
        if segments or vias:
            fail(f"{len(segments)} segments and {len(vias)} vias on the board, but no {ROUTES.name}")
        return 0, 0
    want = expected_segments(routes, fps, chain)
    if len(segments) != len(want) or len(vias) != len(routes["vias"]):
        fail(f"{len(segments)} segments and {len(vias)} vias on the board, {ROUTES.name} draws as {len(want)} and {len(routes['vias'])}")
    net_names = {text(n[1]): text(n[2]) for n in children(board, "net")}
    left = list(want)
    for seg in segments:
        if layer(seg) not in ("F.Cu", "B.Cu"):
            fail(f"a segment on {layer(seg)}")
        if child(seg, "net") is None:
            fail("a segment with no net")
            continue
        net_ref = text(child(seg, "net")[-1])        # KiCad 10 writes (net "name"), older (net number)
        got = (layer(seg), net_names.get(net_ref, net_ref), nums(child(seg, "width"))[0],
               tab(*nums(child(seg, "start"))), tab(*nums(child(seg, "end"))))
        hit = next((w for w in left if w[0] == got[0] and w[1] == got[1] and abs(w[2] - got[2]) < 1e-6
                    and ((close(w[3], got[3]) and close(w[4], got[4])) or (close(w[3], got[4]) and close(w[4], got[3])))), None)
        if hit is None:
            fail(f"a segment of {got[1]} on {got[0]} width {got[2]} from {_k(got[3])} to {_k(got[4])} is not what {ROUTES.name} draws as")
            continue
        left.remove(hit)
        for p in (got[3], got[4]):
            if edge_distance(chain, p) < EDGE_CLEARANCE + got[2] / 2 - TOL:
                fail(f"a segment end at {_k(p)} is too near the edge")
    for w in left[:5]:
        fail(f"{ROUTES.name} draws as a segment of {w[1]} on {w[0]} width {w[2]} from {_k(w[3])} to {_k(w[4])} that the board lacks")
    by_net: dict[str, set] = {}
    for seg in segments:
        net_ref = text(child(seg, "net")[-1])
        by_net.setdefault(net_names.get(net_ref, net_ref), set()).add(nums(child(seg, "width"))[0])
    for net, widths in sorted(by_net.items()):
        want_w = copper.POWER_TRACK if net.lstrip("/") in copper.POWER_NETS else copper.TRACK
        if widths != {want_w}:
            fail(f"{net}'s segments are {sorted(widths)} mm wide, not {want_w} from end to end")
    for via in vias:
        if nums(child(via, "size")) != [copper.VIA] or nums(child(via, "drill")) != [copper.VIA_DRILL]:
            fail(f"a via of size {nums(child(via, 'size'))} drill {nums(child(via, 'drill'))}")
        if child(via, "net") is None:
            fail("a via with no net")
        p = tab(*nums(child(via, "at")))
        if not on_grid(p):
            fail(f"a via at {_k(p)} is off the grid")
        if edge_distance(chain, p) < EDGE_CLEARANCE + copper.VIA / 2 - TOL:
            fail(f"a via at {_k(p)} is too near the edge")
        for ref, hole in HOLES.items():
            if math.dist(p, hole) < HOLE_LAND / 2 + copper.VIA / 2:
                fail(f"a via at {_k(p)} is in {ref}'s land")
    return len(segments), len(vias)


def test_pi_joined(board, fps):
    """No copper joins two of the socket's pads of one net: the Pi joins
    its own header pins (its GND pins, its 3V3 pins), so the board only
    reaches each net's socket pads, and a track from one socket pad to
    another would be copper for nothing.  Followed through the tracks,
    the vias and the through-hole pads, every piece of a net's copper
    touches at most one socket pad."""
    parent: dict = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    def key(layer_, p):
        return (layer_, round(p[0], 2), round(p[1], 2))

    for seg in children(board, "segment"):
        union(key(layer(seg), nums(child(seg, "start"))), key(layer(seg), nums(child(seg, "end"))))
    for via in children(board, "via"):
        at_ = nums(child(via, "at"))
        union(key("F.Cu", at_), key("B.Cu", at_))
    socket_pads: dict[str, list] = {}
    for ref, fp in fps.items():
        for pad in fp.pads():
            if "*.Cu" not in [text(l) for l in child(pad, "layers")[1:]]:
                continue
            at_ = nums(child(pad, "at"))[:2]
            # the file's frame: the footprint's place() gives the tab frame
            x, y = fp.place(*at_)
            kx, ky = x + FX, FY - y
            union(key("F.Cu", (kx, ky)), key("B.Cu", (kx, ky)))
            net = child(pad, "net")
            if ref == "J1" and net:
                socket_pads.setdefault(text(net[-1]), []).append((text(pad[1]), find(key("F.Cu", (kx, ky)))))
    for net, pads in socket_pads.items():
        seen: dict = {}
        for pin, root in pads:
            if root in seen:
                fail(f"copper joins the socket's pads {seen[root]} and {pin} of {net}: the Pi joins them already")
            seen[root] = pin
    return sum(max(0, len(pads) - 1) for pads in socket_pads.values())


def socket_label(pin: int) -> str:
    if pin in pinmap.HEADER_3V3:
        return "3V3"
    if pin in pinmap.HEADER_5V:
        return "5V"
    if pin in pinmap.HEADER_GND:
        return "GND"
    gpio = {p: g for g, p in pinmap.HEADER_PIN.items()}[pin]
    if gpio in pinmap.ID_EEPROM:
        return pinmap.ID_EEPROM[gpio].removeprefix("ID_")
    if gpio in pinmap.OPEN:
        return "nc"
    plug = next(p for p in pinmap.PLUGS if gpio in p.gpio)
    return f"{SIGNAL[plug.bank]}{plug.gpio.index(gpio)}"


def test_plug_silk(board):
    """The plugs' titles and GND bars, which make_pcb.py draws as filled
    polygons, each one piece with what it touches: per plug one polygon
    from the frame's one leg to the other and from the legs' ends to
    the title block's far edge, and one as wide as the bar from below
    the near row's GND label to above the far row's, its centre on the
    GND pads' column; every other filled polygon the silk inside a
    letter of one of those, and nothing else filled on the front."""
    polys = []
    for g in children(board, "gr_poly"):
        if layer(g) != "F.SilkS":
            fail(f"a polygon on {layer(g)}")
        pts = [tab(*nums(xy)) for xy in children(child(g, "pts"), "xy")]
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        polys.append((min(xs), min(ys), max(xs), max(ys)))
    big = []
    for plug in pinmap.PLUGS:
        x1 = PLUG_PIN1_X[plug.ref]
        left, right = x1 - FRAME_OUT[0], x1 + 5 * PITCH + FRAME_OUT[1]
        frames = [q for q in polys if abs(q[0] - left) < 0.1 and abs(q[2] - right) < 0.1]
        if len(frames) != 1 or not (PLUG_TITLE_BAND[0] < frames[0][3] < PLUG_TITLE_BAND[1]
                                    and abs(frames[0][1] - FRAME_LEGS[1]) < 0.1):
            fail(f"the plug at x' {x1}: its title and frame are {frames}, not one piece from x' {left} to {right}")
        gnd_x = x1 + 4 * PITCH
        bars = [q for q in polys if abs((q[0] + q[2]) / 2 - gnd_x) < 0.05 and q[1] < GND_BAR[1] and q[3] > GND_BAR[2]]
        if len(bars) != 1 or not (GND_BAR[0] - 0.01 < bars[0][2] - bars[0][0] < GND_BAR[0] + 0.3
                                  and bars[0][1] > 0.15 and bars[0][3] < PLUG_BANK_BAND[0]):
            fail(f"the plug at x' {x1}: the bar behind its GND pads is {bars}")
        big += frames + bars
        inside = lambda q, b: b[0] < q[0] and b[1] < q[1] and q[2] < b[2] and q[3] < b[3]  # noqa: E731
        islands = [q for q in polys if inside(q, frames[0]) and not any(inside(q, b) or q == b for b in bars)]
        title = PLUG_TITLES[plug.bank]
        want = sum(COUNTERS.get(letter, 0) for letter in title)
        if len(islands) != want:
            fail(f"{plug.ref}'s title block holds {len(islands)} pieces of silk inside letters, not the {want} of {title!r}")
    for q in polys:
        if q not in big and not any(b[0] < q[0] and b[1] < q[1] and q[2] < b[2] and q[3] < b[3] for b in big):
            fail(f"a filled polygon on the front silk at {_k(q[:2])}..{_k(q[2:])} is part of no plug's title or bar")


def test_labels(board):
    """Every socket hole and plug pad named on the front silk, at its own
    column, the socket's in the band for its row and the plug's on the
    line for its row; every GND label of a hole or pad knocked out and
    every VCC, 3V3 or 5V one in a box of its own (the rail labels are
    the condensed RAIL_SIZE, nothing else is: each label is checked
    at its place for the kind it must be), every label the signals'
    height; the title and the version on the silk too."""
    texts = {}
    filled = lambda r: child(r, "fill") is not None and text(child(r, "fill")[1]) not in ("none", "no")  # noqa: E731
    rects = [(tab(*nums(child(r, "start"))), tab(*nums(child(r, "end"))), filled(r)) for r in children(board, "gr_rect")
             if layer(r) == "F.SilkS"]
    boxes = [(a, b) for a, b, f in rects if not f]
    if any(f for _, _, f in rects):
        fail("a filled rectangle on the front silk: the GND bars are polygons, one piece with their labels")
    test_plug_silk(board)
    for r in children(board, "gr_rect"):
        if layer(r) != "F.SilkS":
            fail(f"a rectangle on {layer(r)}")
    boxed = 0
    for t in children(board, "gr_text"):
        if layer(t) not in ("F.SilkS", "B.SilkS"):
            fail(f"text {text(t[1])!r} on {layer(t)}")
        if layer(t) == "B.SilkS" and text(t[1]) not in BACK_TEXTS:
            fail(f"text {text(t[1])!r} on the back")
        at_ = nums(child(t, "at"))
        knockout = any(isinstance(v, sexp.Sym) and v.name == "knockout" for v in child(t, "layer")[2:])
        height, width = nums(child(child(child(t, "effects"), "font"), "size"))   # KiCad writes (size height width)
        size = (width, height)
        kind = silk.rail_kind(text(t[1])) if size == silk.RAIL_SIZE else None
        plug_title = text(t[1]) in PLUG_TITLES.values() and size == PLUG_TITLE_SIZE
        plug_bank = text(t[1]) in PLUG_TITLES and size == PLUG_BANK_SIZE
        if knockout != (kind == "gnd" or plug_title):
            fail(f"text {text(t[1])!r} {'is' if knockout else 'is not'} knocked out")
        if size[1] != (silk.TITLE_SIZE if text(t[1]) == SILK else PLUG_TITLE_SIZE[1] if plug_title
                       else PLUG_BANK_SIZE[1] if plug_bank else silk.SMALL):
            fail(f"text {text(t[1])!r} is {size[1]} high")
        p = tab(*at_[:2])
        around = [b for b in boxes if min(b[0][0], b[1][0]) < p[0] < max(b[0][0], b[1][0])
                  and min(b[0][1], b[1][1]) < p[1] < max(b[0][1], b[1][1])]
        if len(around) != (1 if kind == "vcc" else 0):
            fail(f"text {text(t[1])!r} at {_k(p)} has {len(around)} boxes round it")
        boxed += len(around)
        texts.setdefault(text(t[1]), []).append((*p, at_[2] if len(at_) > 2 else 0.0, layer(t)[0],
                                                 size, knockout, len(around)))
    if boxed != len(boxes):
        fail(f"{len(boxes)} rectangles on the front silk, {boxed} round a rail label")
    def expect(label, x, y, angle=0, side="F", rail=None):
        """One label there, the kind it must be: a rail label (rail "gnd"
        or "vcc") the condensed RAIL_SIZE, knocked out or in one box; any
        other the plain size, neither."""
        if side == "F":
            angle = (angle + FRONT_TURN) % 360
        hits = [p for p in texts.get(label, []) if close(p[:2], (x, y)) and p[2] % 360 == angle and p[3] == side]
        if len(hits) != 1:
            fail(f"label {label!r} at {(x, y)} angle {angle} side {side}: {texts.get(label, [])}")
            return
        size, knockout, around = hits[0][4:]
        want = silk.RAIL_SIZE if rail else (silk.TITLE_SIZE,) * 2 if label == SILK else (silk.SMALL,) * 2
        if size != want:
            fail(f"label {label!r} at {(x, y)} is {size}, not {want}")
        if knockout != (rail == "gnd") or around != (1 if rail == "vcc" else 0):
            fail(f"label {label!r} at {(x, y)} is {'knocked out' if knockout else 'plain'} with {around} boxes")
    for pin in range(1, 41):
        x = SOCKET_PIN1[0] - PITCH * ((pin - 1) // 2)
        if pin in JP4_PINS:
            if socket_label(pin) in texts:
                fail(f"pin {pin} is labelled, where JP4 stands")
            continue
        expect(socket_label(pin), x, BANDS[pin % 2], 90, rail=silk.rail_kind(socket_label(pin)))
    for plug, x1 in zip(pinmap.PLUGS, (PLUG_PIN1_X[p.ref] for p in pinmap.PLUGS)):
        for pin in range(1, 13):
            x = x1 + PITCH * ((pin - 1) % 6)
            if pin in pinmap.PMOD_GND:
                continue        # one piece with the bar behind the pads: test_plug_silk
            label = "VCC" if pin in pinmap.PMOD_VCC else f"G{plug.gpio[pinmap.PMOD_PIN.index(pin)]}"
            expect(label, x, PLUG_LINES[0 if pin <= 6 else 1], rail=silk.rail_kind(label))
        # The bank's name, set by its ink: once, its size, turned with
        # the front, between the frame's legs and in its band.  The
        # title is one piece with its frame: test_plug_silk.
        if PLUG_TITLES[plug.bank] in texts:
            fail(f"{plug.ref}'s title {PLUG_TITLES[plug.bank]!r} is a text, not one piece with its frame")
        hits = [p for p in texts.get(plug.bank, []) if p[4] == PLUG_BANK_SIZE]
        if len(hits) != 1:
            fail(f"{plug.ref}'s {plug.bank!r}: {texts.get(plug.bank, [])}")
        px, py, angle, side, _, knockout, around = hits[0]
        if (side, angle % 360, knockout, around) != ("F", FRONT_TURN, False, 0):
            fail(f"{plug.ref}'s {plug.bank!r} is on {side} at {angle} deg, knocked out {knockout}, {around} boxes")
        if not (x1 - FRAME_OUT[0] < px < x1 + 5 * PITCH + FRAME_OUT[1] and PLUG_BANK_BAND[0] < py < PLUG_BANK_BAND[1]):
            fail(f"{plug.ref}'s {plug.bank!r} is at {_k((px, py))}, outside its frame")
        jx = JUMPERS[plug.jumper]
        expect("VCC", jx, JUMPER_LABEL_Y[0])      # a jumper's labels stay plain
        expect("3V3", jx, JUMPER_LABEL_Y[1])
    expect("WP", JP4_X, JP4_LABEL_Y)         # JP4
    for label, (x, y) in FRONT_TEXTS.items():
        expect(label, x, y)
    for label, (x, y) in BACK_TEXTS.items():
        expect(label, x, y, 0, "B")


def pad_outline(fp: Footprint, pad) -> list[tuple[float, float]]:
    """A pad's corners (its bounding box in its own frame), tab frame."""
    x, y = nums(child(pad, "at"))[:2]
    w, h = nums(child(pad, "size"))[:2]
    prot = nums(child(pad, "at"))[2] if len(nums(child(pad, "at"))) > 2 else fp.angle
    a = math.radians(prot - fp.angle)
    out = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        lx = x + dx * math.cos(a) + dy * math.sin(a)
        ly = y - dx * math.sin(a) + dy * math.cos(a)
        out.append(fp.place(lx, ly))
    return out


def courtyard_points(fp: Footprint) -> list[tuple[float, float]]:
    """Points along the courtyard's drawing, tab frame: line and arc ends,
    an arc's mid-point, a polygon's corners, a circle's rim 10 degrees apart."""
    pts = []
    for g in fp.drawing(lambda l: l.endswith(".CrtYd")):
        if g[0] == sexp.Sym("fp_circle"):
            cx, cy = nums(child(g, "center"))[:2]
            r = math.dist((cx, cy), nums(child(g, "end"))[:2])
            pts.extend(fp.place(cx + r * math.cos(a), cy + r * math.sin(a))
                       for a in (math.radians(d) for d in range(0, 360, 10)))
            continue
        for key in ("start", "mid", "end"):
            if child(g, key):
                pts.append(fp.place(*nums(child(g, key))[:2]))
        if child(g, "pts"):
            for xy in children(child(g, "pts"), "xy"):
                pts.append(fp.place(*nums(xy)))
    return pts


def courtyard(fp: Footprint) -> list[tuple[float, float]]:
    """The courtyard's bounding box corners, tab frame; empty without one."""
    pts = courtyard_points(fp)
    if not pts:
        return []
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]


def test_edge_clearance(board, fps):
    chain = outline_chain(board)
    for ref, fp in fps.items():
        for pad in fp.pads():
            for p in pad_outline(fp, pad):
                if ref in OVERHANGS and p[1] < PLUG_EDGE_Y + EDGE_CLEARANCE + TOL:
                    continue    # at or over the plug edge, by design
                if not inside(chain, p):
                    fail(f"{ref} pad {text(pad[1])} is off the board at {_k(p)}")
                d = edge_distance(chain, p)
                if d < EDGE_CLEARANCE - TOL:
                    fail(f"{ref} pad {text(pad[1])} is {d:.2f} from the edge at {_k(p)}")


def test_courtyards(board, fps):
    chain = outline_chain(board)
    boxes = {}
    for ref, fp in fps.items():
        box = courtyard(fp)
        if not box:
            fail(f"{ref} has no courtyard")
        boxes[ref] = box
        out = [p for p in courtyard_points(fp) if not inside(chain, p)]
        if ref in OVERHANGS:
            # Over the plug edge freely; past another edge only by the margin.
            out = [p for p in out if p[1] >= PLUG_EDGE_Y - TOL and edge_distance(chain, p) > COURTYARD_OUT + TOL]
        if out:
            fail(f"{ref}'s courtyard leaves the board at {[_k(p) for p in out[:3]]}")
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if (a in BACK) != (b in BACK):
                continue     # one each side: KiCad checks courtyards per side, and so does this
            (ax0, ay0), _, (ax1, ay1), _ = boxes[a]
            (bx0, by0), _, (bx1, by1), _ = boxes[b]
            if ax0 < bx1 - TOL and bx0 < ax1 - TOL and ay0 < by1 - TOL and by0 < ay1 - TOL:
                fail(f"{a}'s and {b}'s courtyards overlap")


def test_header(board):
    tb = child(board, "title_block")
    got = {text(x[0]): text(x[1]) for x in tb[1:] if isinstance(x, list) and len(x) == 2} if tb else {}
    for key, want in TITLE_BLOCK.items():
        if got.get(key) != want:
            fail(f"title block {key} is {got.get(key)!r}, not {want!r}")
    thickness = nums(child(child(board, "general"), "thickness"))
    if thickness != [THICKNESS]:
        fail(f"board thickness is {thickness}, not {THICKNESS}")


def test_silk_rules():
    """The rules DRC checks the silk by are the ones this board was laid
    out to: the project's silk clearance, and the rule file's two rules
    with their clearances.  Without them KiCad checks the silk against
    nothing and the report's silence means nothing.  And the project's
    net classes are the widths the copper is drawn at."""
    rules = json.loads(PROJECT.read_text())["board"]["design_settings"]
    if rules["rules"]["min_silk_clearance"] != SILK_CLEARANCE:
        fail(f"{PROJECT.name}'s min_silk_clearance is {rules['rules']['min_silk_clearance']}, not {SILK_CLEARANCE}")
    for kind in ("silk_overlap", "silk_over_copper", "silk_edge_clearance", "nonmirrored_text_on_back_layer",
                 "mirrored_text_on_front_layer"):
        if rules["rule_severities"].get(kind) not in ("warning", "error"):
            fail(f"{PROJECT.name} does not report {kind}")
    # The net classes KiCad's own router would draw with are the board's.
    classes = {c["name"]: c for c in json.loads(PROJECT.read_text())["net_settings"]["classes"]}
    for name, width in (("Default", copper.TRACK), ("Power", copper.POWER_TRACK)):
        got_c = classes.get(name, {})
        if (got_c.get("track_width"), got_c.get("via_diameter"), got_c.get("via_drill"), got_c.get("clearance")) \
                != (width, copper.VIA, copper.VIA_DRILL, copper.CLEARANCE):
            fail(f"{PROJECT.name}'s net class {name} is not {width} mm tracks, {copper.VIA}/{copper.VIA_DRILL} vias")
    patterns = {p["pattern"] for p in json.loads(PROJECT.read_text())["net_settings"]["netclass_patterns"]
                if p["netclass"] == "Power"}
    for net in copper.POWER_NETS:
        full = net if net in ("GND", "+3V3") else "/" + net
        if not any(fnmatch.fnmatchcase(full, pat) for pat in patterns):
            fail(f"{PROJECT.name} does not put {full} in the Power net class")
    if not RULES.exists():
        fail(f"{RULES.name} is missing")
    found = {str(find(r, "condition")[1]): str(find(find(r, "constraint"), "min")[1])
             for r in find_all(sexp.parse("(rules " + "\n".join(
                 line for line in RULES.read_text().splitlines() if not line.startswith("#")) + ")"), "rule")
             if str(find(r, "constraint")[1]) == "silk_clearance"}
    want = {"A.Type == 'Pad' || B.Type == 'Pad'": f"{SILK_CLEARANCE}mm",
            "(A.Type == 'Via' && B.Type == '*Text') || (B.Type == 'Via' && A.Type == '*Text')": f"{SILK_VIA}mm"}
    if found != want:
        fail(f"{RULES.name}'s silk rules are {found}, not {want}")


def test_regenerated():
    if not REGEN.exists():
        fail(f"{REGEN.relative_to(ROOT)} is missing: run scripts/kicad10.sh pcb-check")
    if REGEN.read_bytes() != PCB.read_bytes():
        fail(f"{PCB.name} differs from a fresh {REGEN.relative_to(ROOT)}: regenerate and commit it")


#: What DRC names at each end of a connection the Pi makes: a socket pad
#: or the nearest track or via of that pad's island (never another
#: part's pad: an island without a socket pad would be one more
#: unrouted connection than the Pi makes, which the count catches).
SOCKET_PAD = re.compile(r'^(PTH pad \d+ \[[^\]]*\] of J1|Track \[[^\]]*\] on [FB]\.Cu, length [\d.]+ mm|Via \[[^\]]*\] .*)$')


def test_drc(report: Path, unrouted: int, pi_joined: int | None):
    """KiCad's DRC found nothing but the accepted kinds, and exactly the
    unrouted connections expected: all the netlist implies before
    routing; once routes.json is on the board, only the ones between
    the socket's own pads of a net, which the Pi makes (pi_joined of
    them, from test_pi_joined)."""
    if not report.exists():
        fail(f"{report.relative_to(ROOT)} is missing: run scripts/kicad10.sh pcb-check")
    lines = report.read_text().splitlines()
    if not lines or not lines[0].startswith("** Drc report for"):
        fail(f"{report} is not a KiCad DRC report")
    # A finding is its "[kind]: ..." line followed by indented lines: the
    # severity, then one "@(x, y): item" per item involved.
    findings: list[tuple[str, list[str]]] = []
    for line in lines:
        m = re.match(r'^\[(\w+)\]: (.*)$', line)
        if m:
            findings.append((m.group(1), []))
        elif findings and (m := re.match(r'^    @\([^)]*\): (.*)$', line)):
            findings[-1][1].append(m.group(1))
    bad: dict[str, int] = {}
    accepted: dict[str, int] = {}
    got = 0
    for kind, items in findings:
        if kind == "unconnected_items":
            if pi_joined is not None and not (items and all(SOCKET_PAD.match(item) for item in items)):
                fail(f"DRC finds a connection unrouted that is not between the socket's own pads: {items}")
            got += 1
            continue
        accept = DRC_ACCEPTED.get(kind)
        if accept is None or not items or not accept.match(" | ".join(items)):
            bad[kind] = bad.get(kind, 0) + 1
        else:
            accepted[kind] = accepted.get(kind, 0) + 1
    if bad:
        fail(f"DRC reports {', '.join(f'{n} {k}' for k, n in bad.items())}; see {report.relative_to(ROOT)}")
    if accepted != DRC_ACCEPTED_COUNT:
        fail(f"DRC reports {accepted} of the findings the board accepts, not {DRC_ACCEPTED_COUNT}; "
             f"see {report.relative_to(ROOT)}")
    expected = unrouted if pi_joined is None else pi_joined
    if got != expected:
        fail(f"DRC counts {got} unrouted connections, {'the netlist implies' if pi_joined is None else 'the Pi makes'} {expected}")
    # Parity findings (footprint_symbol_mismatch and the like) are kinds
    # not accepted above; kicad-cli prints their count, the report only lists them.
    return got


def main() -> int:
    board = sexp.parse(PCB.read_text())
    fps = footprints(board)
    parts, nets, unrouted = read_netlist(NETLIST)
    test_outline(board)
    test_socket(fps)
    test_plugs(fps)
    test_holes(fps)
    test_parts(fps, parts, nets)
    test_dnp(fps)
    test_placed(fps)
    test_references(board, fps)
    routes = json.loads(ROUTES.read_text()) if ROUTES.exists() else None
    segments, vias = test_copper(board, fps, routes)
    jogs = test_jogs(routes, fps, outline_chain(board)) if routes is not None else 0
    pi_joined = test_pi_joined(board, fps)
    test_labels(board)
    test_edge_clearance(board, fps)
    test_courtyards(board, fps)
    test_header(board)
    test_silk_rules()
    test_regenerated()
    got = test_drc(DRC_REPORT, unrouted, pi_joined if routes else None)
    copper = (f"{segments} track segments and {vias} vias, no jog a single diagonal could replace "
              f"({jogs} stand, something in the way), "
              f"every connection routed but the {got} the Pi makes between its own pins"
              if routes else f"{got} connections still to route")
    print(f"{PCB.name}: outline, {len(fps)} footprints placed, {len(nets)} pad nets, courtyards, "
          f"edge clearance, labels, silk rules, title block, regeneration and DRC checked: OK; {copper}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
