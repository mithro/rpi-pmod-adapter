#!/usr/bin/env python3
"""Route the board: every net's tracks and vias, chosen by a SAT solver.

The copper runs on a 1.27 mm grid, half the 2.54 pitch of the socket and
the plugs, so that a track fits between two neighbouring holes: column
c is at x' 1.44 + 1.27 c (J2's pad 1 is column 0, the socket's pin 39
column 6, J4's pad 6 column 46), row r at y' 5.40 + 1.27 r (the plugs'
pin 7-12 row is row 0, their 1-6 row -2, the socket's even row 15 and
odd row 17).  Row -3 runs along the plug edge under the pins, row 16
between the socket's two rows, row 18 above them under the far edge.

Every net is a path or a tree over the grid's cells on the two copper
layers: a cell is one net's or nobody's on each layer, a net steps
between neighbouring cells on a layer or through a via between the
layers, and a through-hole pad joins both layers for its net.  The
Pi joins its own header pins of a net (its eight GND pins, its two
3V3 pins), so the socket's pads of a net count as one place, reached
through any of them and never joined to each other by copper: every
other pad of the net is routed to some socket pad.  The routing
minimises the vias first, then the copper as it is drawn, its length
and its turns; the crossings (a cell carrying two different nets, one
on each layer) only break ties.  make_pcb.py cuts every corner of a route to a
45-degree diagonal, so a staircase of single steps is drawn as one
straight diagonal, shorter than the two sides it replaces.  The
objective counts that: every corner cut is copper saved, and every
separate diagonal (a lone corner, or a staircase from its first corner
to its last) is two turns to pay for.  So a track that must shift
sideways does it on one long diagonal, not on an L's two sides nor on
several short jogs, and a track that need not shift runs straight.
Beside a pad make_pcb.py may have to cut a corner short; a staircase
through such a corner would be drawn with a kink, and is priced as one
(W_KINK), so the diagonal goes where it can be drawn whole.  Three
searches take the jogs out: patches re-solved by CP-SAT, each net laid
again from end to end (straighten), and each stretch found drawn on
more diagonals than it needs (jogs) re-solved with every net about it
free to move (untangle).

A net is one width from end to end (copper.py), so a power net, wider
than a signal, is kept out of the cells where its track would not clear
another net's pad or the board's edge.  No via stands under the silk:
the labels and outlines come with the pads, and a cell whose via would
touch one takes none.  No copper enters the land round a mounting
hole, where the standoff and the screw's head sit.

OR-tools' CP-SAT solver picks the routes, a patch of the board at a
time: a model of all the nets at once has no answer in reasonable
time.  A maze router goes first (every net by Dijkstra over the cells,
costed as the solver costs them, over and over with the others in
place, a cell two nets want priced ever higher until they part:
negotiated congestion, as PathFinder) and leaves at most a few cells
still shared; CP-SAT re-solves the copper in a small square around
each such cell with the rest fixed, which makes the routing legal; then
it keeps re-solving random patches, keeping each result that is no
worse, and every so often lays each net again from end to end with the
rest fixed (straighten), for as long as it is given.  The pads it routes between come
from tmp/pads.json, which scripts/make_pcb.py writes; the routes go to
routes.json, which make_pcb.py reads back onto the board.  With
--resume the search starts from a routes.json instead of the maze
router's: one made under other rules is first repaired, a patch round
each step these rules do not allow re-solved the same way.

Run: scripts/kicad10.sh route (then pcb)
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

from ortools.sat.python import cp_model

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

from copper import (CHAMFER, CLEARANCE, EDGE_CLEARANCE, MARGIN, POWER_TRACK, SILK_VIA, TRACK, VIA, VIA_DRILL,  # noqa: E402
                    edge_distance, is_power, segment_clear, silk_clear, width_of)
from copper import pad_box as copper_pad_box  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

#: The grid, tab frame.
COL0, ROW0, PITCH = 1.44, 5.40, 1.27
COLS = range(0, 51)
ROWS = range(-4, 19)
#: The rules, mm: the clearance to a plain hole; the track, the via and
#: the clearances come from copper.py.  A cell is kept clear for the
#: signals' track and, apart, for the power nets' wider one.
HOLE_CLEARANCE = 0.25
#: A pad is on its cell if its centre is within this of the cell's.
ON_GRID = 0.15
#: An SMD pad may sit this far off its cell and reach it by a stub.  A
#: pad off the grid along its part's length (a 0603's signal pad, 0.38
#: mm from one column and 0.89 from the next) takes the cell on the
#: side away from the part's body, and the track runs straight on from
#: there for a step: it comes into the pad square on and on its centre
#: line, and bends a step out, not on the pad's edge under the body.
STUB = 0.9
#: The socket: its pads of one net are joined on the Pi, not here.
SOCKET = "J1"
#: How many columns beyond its pads' span a two-pad net may wander.
WANDER = 8
#: The objective's weights: a via; a crossing; a grid step of track
#: (1.27 mm); what a corner saves of it, cut to its diagonal (0.635 off
#: each leg, 0.898 put back: 0.372 mm); and a diagonal, for its two
#: turns, a little over the two corners it cuts (so a track that could
#: run straight does, and does not sidestep a cell on a diagonal for
#: nothing).  A crossing only breaks ties: of two
#: routes drawn alike, the one that passes over fewer others.  (At two
#: steps each, as it once was, a track took a jog to dodge one.)
W_VIA, W_CROSS, W_STEP, W_CUT, W_RUN = 100000, 1, 1000, 300, 650
#: A staircase with a kink in it (Grid.kinked): what a track pays for a
#: diagonal that make_pcb.py cannot draw straight.  Less than a step:
#: it picks between routes of one length, and never sends a track the
#: long way round (at two steps it once did, on a hairpin).
W_KINK = 500
#: The grid the shape of a routing is judged on: the last one made.
GRID = None
#: The searches over a patch of the board with the rest fixed: the
#: patch's half-width in cells for the improvement search, and how long
#: each solve gets.
LNS_RADIUS, LNS_SECONDS = 3, 20.0
#: The maze router's negotiation: a contested cell's first price (in
#: steps, per other net on it), its growth per round, and the grudge a
#: contested cell gains per round; neither has a ceiling, so a cell
#: fought over for long becomes dearer than any detour or via, and
#: the only cells still shared at the end are ones with no way around.
PRICE0, PRICE_GROWTH, PRICE_MAX, GRUDGE = 0.5, 1.1, 1e6, 1.0
#: The improvement search straightens every net after this many patches.
STRAIGHTEN_EVERY = 20
#: The improvement search writes its best routes out this often, seconds.
SAVE_EVERY = 60.0
#: How many rounds the maze router negotiates before resolve() takes over.
MAZE_ROUNDS = 500

LAYERS = ("F", "B")


def gx(c: int) -> float:
    return COL0 + PITCH * c


def gy(r: int) -> float:
    return ROW0 + PITCH * r


#: The power nets' own lines.  A 0.6 mm track needs 1.35 mm from a
#: 1.7 mm pad's centre, so it cannot run in the row or column next to a
#: row of pins (1.27 mm off), nor pass between two pins.  Two lines are
#: its own.  Row -4, a lane along the bottom edge at y' 0.88 that only
#: power may use: 0.58 mm inside the edge and 0.285 mm below a signal in
#: row -3, so both layers keep their signal lane under the plugs and
#: the 3V3 for the three jumpers runs beside it.  No power track runs
#: along row -3 itself, where it would be 0.11 mm from another in the
#: lane.  Column 45, past
#: the socket's pin-1 end, at x' 58.69 from row POWER_COL_FROM up: the
#: one line that clears both pin 2 (1.41 mm; the 5V pins have no pad on
#: the back, make_pcb.NO_BACK_PAD, so it is the pin's bare hole the
#: track passes) and the mounting hole's land, by which 3V3 leaves
#: pin 1 round the end of the socket.  Where
#: the column changes x a power track may not run straight on (it would
#: be drawn 5 degrees off): it turns above.
POWER_LANE = -4
#: The lane is 3V3's alone.  GND in it would drop from each plug's GND
#: pin through row -3 on the lane's other layer, as 3V3's risers do on
#: theirs, and the two between them would cut the signals' lane at
#: every plug on both layers; GND reaches the plugs from the board side.
LANE_NETS = ("+3V3",)
POWER_ROW_Y = {POWER_LANE: 0.88}
POWER_COL_X = {45: 58.69}
POWER_COL_FROM = 12


def cell_xy(c: int, r: int, power: bool = False) -> tuple[float, float]:
    """Where a cell's track runs: the grid's point, or for a power net its own line's."""
    x, y = gx(c), gy(r)
    if power:
        y = POWER_ROW_Y.get(r, y)
        if c in POWER_COL_X and r >= POWER_COL_FROM:
            x = POWER_COL_X[c]
    return x, y


def nearest(x: float, y: float) -> tuple[int, int, float]:
    """The grid cell nearest a point and how far the point is from it."""
    c = round((x - COL0) / PITCH)
    r = round((y - ROW0) / PITCH)
    return c, r, math.hypot(x - gx(c), y - gy(r))


def pad_box(pad) -> tuple[float, float]:
    """A pad's half-sizes along x and y on the board."""
    if abs(pad["rot"] % 180 - 90) < 1e-6:
        return pad["sy"] / 2, pad["sx"] / 2
    if abs(pad["rot"] % 180) > 1e-6:
        raise SystemExit(f"{pad['ref']} pad {pad['pad']} is turned {pad['rot']}: not on the grid's axes")
    return pad["sx"] / 2, pad["sy"] / 2


class Grid:
    """What each cell of each layer may carry, from the pads and the outline."""

    def __init__(self, data: dict) -> None:
        self.outline = data["outline"]
        # (layer, c, r) -> net name whose pad reserves the cell, or "" for nobody's
        self.reserved: dict[tuple[str, int, int], str] = {}
        # the same for a power net's wider track
        self.power_reserved: dict[tuple[str, int, int], str] = {}
        self.no_via: set[tuple[int, int]] = set()
        self.power_only: set[tuple[str, int, int]] = set()    # the power lane's cells
        self.track_ok: set[tuple[str, int, int]] = set()
        self.terminals: dict[str, list[dict]] = defaultdict(list)   # net -> pad terminals
        self.pad_cells: dict[tuple[int, int], dict] = {}            # THT pad cells

        for c in COLS:
            for r in ROWS:
                d = edge_distance(gx(c), gy(r), self.outline)
                if r == POWER_LANE:
                    self.power_only |= {(layer, c, r) for layer in LAYERS}
                elif d < EDGE_CLEARANCE + TRACK / 2 + MARGIN:
                    for layer in LAYERS:
                        self.reserved[(layer, c, r)] = ""
                if edge_distance(*cell_xy(c, r, True), self.outline) < EDGE_CLEARANCE + POWER_TRACK / 2 + MARGIN:
                    for layer in LAYERS:
                        self.power_reserved[(layer, c, r)] = ""
                if d < EDGE_CLEARANCE + VIA / 2 + MARGIN:
                    self.no_via.add((c, r))

        # Where each SMD part's body is: its courtyard's middle.
        self.bodies = {c["ref"]: ((c["x0"] + c["x1"]) / 2, (c["y0"] + c["y1"]) / 2) for c in data.get("courtyards", [])}
        for pad in data["pads"]:
            self.add_pad(pad)
        self.boxes = [copper_pad_box(pad) for pad in data["pads"]]
        self._hard: dict[tuple, bool] = {}
        global GRID
        GRID = self
        # No via under the silk, on either side.
        silk = data.get("silk", [])
        self.silk_cells = {(c, r) for c in COLS for r in ROWS if not silk_clear((gx(c), gy(r)), silk)}
        self.no_via |= self.silk_cells
        # The socket's pads of a net are one terminal, the socket node
        # ("S", net, 0), joined to each of them: the Pi joins them.  A net
        # with nothing but socket pads (its 5V pins, an unconnected
        # GPIO) or one pad is nothing to route.
        for net in list(self.terminals):
            terms = self.terminals[net]
            socket = [t for t in terms if t["ref"] == SOCKET]
            rest = [t for t in terms if t["ref"] != SOCKET]
            if not rest or len(terms) < 2:
                del self.terminals[net]
            elif socket:
                self.terminals[net] = rest + [{"node": ("S", net, 0), "x": None, "y": None, "layer": None,
                                               "ref": SOCKET, "pad": "*", "pads": [t["node"] for t in socket]}]
        # The courtyards in the dump are not used: copper under a part's
        # body is fine, and the pads' clearances keep it off the pads.

    def add_pad(self, pad: dict) -> None:
        net = pad["net"]
        hx, hy = pad_box(pad)
        land = pad.get("land", 0) / 2     # a mounting hole's standoff land: no copper in it
        tht = pad["drill"] > 0 and len(pad["layers"]) == 2
        c, r, off = nearest(pad["x"], pad["y"])
        if net and tht:
            if off > ON_GRID:
                raise SystemExit(f"{pad['ref']} pad {pad['pad']} is {off:.2f} off the grid")
            self.pad_cells[(c, r)] = pad
            self.terminals[net].append({"node": ("P", c, r), "x": pad["x"], "y": pad["y"], "layer": None,
                                        "ref": pad["ref"], "pad": pad["pad"]})
        elif net:
            (layer,) = pad["layers"]
            lead = None
            if off > ON_GRID and pad["ref"] in self.bodies:
                # Off the grid: the cell on the far side from the body,
                # along whichever axis the pad is off it, and straight on.
                bx, by = self.bodies[pad["ref"]]
                dx, dy = pad["x"] - gx(c), pad["y"] - gy(r)
                if abs(dx) > ON_GRID and abs(dy) <= ON_GRID:
                    lead = (1 if pad["x"] > bx else -1, 0)
                    c = (math.ceil if lead[0] > 0 else math.floor)((pad["x"] - COL0) / PITCH)
                elif abs(dy) > ON_GRID and abs(dx) <= ON_GRID:
                    lead = (0, 1 if pad["y"] > by else -1)
                    r = (math.ceil if lead[1] > 0 else math.floor)((pad["y"] - ROW0) / PITCH)
                off = math.hypot(pad["x"] - gx(c), pad["y"] - gy(r))
            if off > STUB:
                raise SystemExit(f"{pad['ref']} pad {pad['pad']} is {off:.2f} from a cell, past a stub's reach")
            self.terminals[net].append({"node": (layer, c, r), "x": pad["x"], "y": pad["y"], "layer": layer,
                                        "ref": pad["ref"], "pad": pad["pad"], "lead": lead})
            if lead:
                # The stub's cell is the pad's net's, like the pad's own.
                for reserved in (self.reserved, self.power_reserved):
                    reserved[(layer, c, r)] = net if reserved.get((layer, c, r), net) == net else ""
                self.no_via.add((c, r))
        # Cells a track could not sit in without touching the pad's copper
        # are the pad's net's alone; a hole keeps its clearance from both
        # layers; a via needs more room than a track.
        reach_t = CLEARANCE + TRACK / 2 + MARGIN
        reach_p = CLEARANCE + POWER_TRACK / 2 + MARGIN
        reach_v = CLEARANCE + VIA / 2 + MARGIN
        hole = pad["drill"] / 2 + HOLE_CLEARANCE + MARGIN if pad["drill"] > 0 else 0
        for cc in COLS:
            for rr in ROWS:
                dx = abs(gx(cc) - pad["x"])
                dy = abs(gy(rr) - pad["y"])
                px, py = cell_xy(cc, rr, True)
                pdx, pdy = abs(px - pad["x"]), abs(py - pad["y"])
                near_track = dx < hx + reach_t and dy < hy + reach_t
                near_power = pdx < hx + reach_p and pdy < hy + reach_p
                near_via = dx < hx + reach_v and dy < hy + reach_v
                dist, pdist = math.hypot(dx, dy), math.hypot(pdx, pdy)
                if land:
                    # The land is not copper: a track's own edge stays out of it.
                    near_track = dist < land + TRACK / 2 + MARGIN
                    near_power = pdist < land + POWER_TRACK / 2 + MARGIN
                    near_via = dist < land + VIA / 2 + MARGIN
                for near, width, reserved, far in ((near_track, TRACK, self.reserved, dist),
                                                   (near_power, POWER_TRACK, self.power_reserved, pdist)):
                    if not (near or far < hole + width / 2):
                        continue
                    for layer in (LAYERS if tht or not net or pad["drill"] > 0 else pad["layers"]):
                        key = (layer, cc, rr)
                        if key in reserved and reserved[key] != net:
                            reserved[key] = ""       # two different claims: nobody's
                        else:
                            reserved[key] = net
                if near_via or dist < hole + VIA / 2:
                    self.no_via.add((cc, rr))


    def hard(self, net: str, layer: str, cell: tuple[int, int], d1: tuple[int, int], d2: tuple[int, int]) -> bool:
        """Whether a corner of the net's track at a cell, its legs going
        off d1 and d2, cannot be cut its full length: make_pcb.py would
        cut it shorter to clear a pad or the edge (copper.chamfer)."""
        key = (net, layer, cell, frozenset((d1, d2)))
        if key not in self._hard:
            x, y = cell_xy(*cell, is_power(net))
            a = (x + d1[0] * CHAMFER, y + d1[1] * CHAMFER)
            b = (x + d2[0] * CHAMFER, y + d2[1] * CHAMFER)
            edge = lambda p: edge_distance(p[0], p[1], self.outline)  # noqa: E731
            self._hard[key] = not segment_clear(net, a, b, width_of(net), self.boxes, edge, layer)
        return self._hard[key]

    def kinked(self, net: str, three: tuple) -> bool:
        """Whether a staircase's two corners (stairs()'s three steps)
        cannot both be cut in full: drawn, the diagonal would have a
        kink in it, one corner's cut shorter than the other's."""
        (layer, p, q), k1, k2 = three
        before = next(v for v in k1[1:] if v != p)
        after = next(v for v in k2[1:] if v != q)
        along = (q[0] - p[0], q[1] - p[1])
        back = (-along[0], -along[1])
        return (self.hard(net, layer, p, (before[0] - p[0], before[1] - p[1]), along)
                or self.hard(net, layer, q, back, (after[0] - q[0], after[1] - q[1])))

    def allowed(self, net: str, layer: str, c: int, r: int) -> bool:
        if (c, r) in self.pad_cells:
            return False     # a through-hole pad's cell is the pad's, on both layers
        if (layer, c, r) in self.power_only and net not in LANE_NETS:
            return False
        owner = self.reserved.get((layer, c, r))
        if owner is not None and owner != net:
            return False
        if is_power(net):
            owner = self.power_reserved.get((layer, c, r))
        return owner is None or owner == net


def pad_nodes_of(terms: list) -> list:
    """The pad nodes of a net's terminals, the socket node's pads included."""
    return [n for t in terms for n in (t["pads"] if t["node"][0] == "S" else [t["node"]])]


def net_graph(grid: Grid, net: str) -> tuple[set, set, list, int]:
    """A net's nodes, edges, terminals and k (its terminals less one)."""
    terms = grid.terminals[net]
    tnodes = pad_nodes_of(terms)
    if len(set(tnodes)) != len(tnodes):
        raise SystemExit(f"{net}: two pads on one cell")
    k = len(terms) - 1
    if k == 0:
        raise SystemExit(f"{net}: one pad only")
    # The cells this net may use: around its pads, the whole height.
    cs = [n[1] for n in tnodes]
    lo, hi = (min(cs) - WANDER, max(cs) + WANDER) if k == 1 else (min(COLS), max(COLS))
    pad_nodes = {n for n in tnodes if n[0] == "P"}
    nodes = set(pad_nodes)
    for c in COLS:
        if not lo <= c <= hi:
            continue
        for r in ROWS:
            for layer in LAYERS:
                if grid.allowed(net, layer, c, r):
                    nodes.add((layer, c, r))
    for t in terms:
        if t["node"][0] != "S" and t["node"] not in nodes:
            raise SystemExit(f"{net}: {t['ref']} pad {t['pad']} cell {t['node']} is not free for it")

    def layer_node(layer, c, r):
        if ("P", c, r) in pad_nodes:
            return ("P", c, r)
        n = (layer, c, r)
        return n if n in nodes else None

    # A pad that leads out (Grid.add_pad): its cell's one edge is straight on.
    leads = {t["node"]: (t["node"][0], t["node"][1] + t["lead"][0], t["node"][2] + t["lead"][1])
             for t in terms if t.get("lead")}
    edges = set()
    for layer in LAYERS:
        for c in COLS:
            for r in ROWS:
                a = layer_node(layer, c, r)
                if a is None:
                    continue
                for dc, dr in ((1, 0), (0, 1)):
                    far = (layer, c + dc, r + dr)
                    if leads.get(a, far) != far or leads.get(far, a) != a:
                        continue       # a leading pad's cell: only straight on from it
                    if dr and is_power(net) and cell_xy(c, r, True)[0] != cell_xy(c, r + dr, True)[0]:
                        continue       # the power column changes x here: no straight on
                    if dc and is_power(net) and r == POWER_LANE + 1:
                        continue       # not along the signals' lane, 0.71 mm above the power lane
                    if c + dc in COLS and r + dr in ROWS:
                        b = layer_node(layer, c + dc, r + dr)
                        if b is not None and b != a:
                            edges.add((a, b) if a < b else (b, a))
    for c in COLS:
        for r in ROWS:
            if (c, r) in grid.no_via:
                continue
            a, b = ("F", c, r), ("B", c, r)
            if a in nodes and b in nodes:
                edges.add((a, b) if a < b else (b, a))
    for t in terms:
        if t["node"][0] == "S":        # the socket node, an edge to each of its pads
            nodes.add(t["node"])
            for pad in t["pads"]:
                edges.add((pad, t["node"]))
    return nodes, edges, terms, k


def is_via(a, b) -> bool:
    return a[0] in LAYERS and b[0] in LAYERS and a[1:] == b[1:]


def is_cell(node) -> bool:
    """A cell on a layer: not a through-hole pad, not the socket node."""
    return node[0] in LAYERS


HEADINGS = {(1, 0): "E", (-1, 0): "W", (0, 1): "N", (0, -1): "S"}
ALONG_ROW = ("E", "W")


STEP_OF = {"E": (1, 0), "W": (-1, 0), "N": (0, 1), "S": (0, -1)}


def heading(a, b) -> str:
    """Which way a step of track goes, "E", "W", "N" or "S"; "" for a via
    or the socket node's edge."""
    if a[0] == "S" or b[0] == "S" or is_via(a, b):
        return ""
    return HEADINGS[(b[1] - a[1], b[2] - a[2])]


def turns(first: str, second: str) -> bool:
    """Whether two headings make a corner: one along a row, one along a column."""
    return bool(first and second) and (first in ALONG_ROW) != (second in ALONG_ROW)


def edge_key(a, b):
    """A step of track as (layer, cell, cell), the cells in order; None
    for a via, the socket node's edge or a step between two pads."""
    if not heading(a, b):
        return None
    layer = a[0] if a[0] in LAYERS else b[0]
    if layer not in LAYERS:
        return None
    return (layer, min(a[1:], b[1:]), max(a[1:], b[1:]))


def corner_cells(used) -> set:
    """The cells where a net's copper turns: a step along the row and a
    step along the column meet there (a corner, or a T's branch)."""
    seen: dict[tuple, set] = defaultdict(set)
    for a, b in used:
        way = heading(a, b)
        if way:
            for v in (a, b):
                if is_cell(v):
                    seen[v].add(way in ALONG_ROW)
    return {v for v, ways in seen.items() if len(ways) == 2}


def stairs(edges) -> list[tuple]:
    """The places where two corners one step apart make one diagonal: a
    step between two cells, the step into its first cell and the step
    out of its second, those two parallel and on opposite sides of it
    (on the same side they would make a hairpin).  Each as the three
    steps' keys (edge_key), the middle one first, for every such three
    among the edges given."""
    keys = {edge_key(a, b) for a, b in edges} - {None}
    middles = {edge_key(a, b) for a, b in edges if is_cell(a) and is_cell(b) and not is_via(a, b)}
    out = []
    for layer, p, q in sorted(middles):
        side = (0, 1) if q[1] == p[1] else (1, 0)      # across the step
        for s in (1, -1):
            before = (p[0] - s * side[0], p[1] - s * side[1])
            after = (q[0] + s * side[0], q[1] + s * side[1])
            k1 = (layer, min(before, p), max(before, p))
            k2 = (layer, min(q, after), max(q, after))
            if k1 in keys and k2 in keys:
                out.append(((layer, p, q), k1, k2))
    return out


def kinks(used, net: str) -> list[tuple]:
    """A net's staircases with a kink in them (Grid.kinked)."""
    return [three for three in stairs(used) if GRID.kinked(net, three)]


def diagonals(used, net: str) -> int:
    """How many separate diagonals a net's copper is drawn with: its
    corners, less one for each two of them that run into one another
    (a kinked staircase's two do not)."""
    return len(corner_cells(used)) - len(stairs(used)) + len(kinks(used, net))


def other_layer(node):
    return (("B" if node[0] == "F" else "F"), node[1], node[2])


def maze_route(grid: Grid, order: list[str], graphs: dict, rounds: int = MAZE_ROUNDS, seed: int = 0,
               fixed: dict[tuple, str] | None = None, start: dict[str, set] | None = None,
               say=None) -> dict[str, set]:
    """Every net by Dijkstra, costed as the solver costs it, over and over
    with the others in place: a cell another net holds may be taken at a
    price that rises each round, and a cell fought over keeps a grudge,
    until no cell has two nets (negotiated congestion, as PathFinder).
    Each pad joins the net's tree by the cheapest path.  When the rounds
    run out some cells may still be shared: resolve() settles them.
    Cells in `fixed` (layer node -> net) are other, settled nets' copper:
    not for taking at any price.  Given `start`, some nets' routes to
    begin from: those nets are left as they lie, and only a net with no
    route, or one on a cell another net has come to share, is laid
    again."""
    fixed = fixed or {}
    holders: dict[tuple, set] = defaultdict(set)     # layer node -> nets on it
    routed: dict[str, set] = {}
    for net, used in (start or {}).items():
        routed[net] = set(used)
        for a, b in used:
            for v in (a, b):
                if is_cell(v):
                    holders[v].add(net)
    hot: set[str] = set()
    grudge: dict[tuple, float] = defaultdict(float)
    price = PRICE0
    rng = random.Random(seed)
    order = list(order)
    for round_ in range(rounds):
        for net in order:
            if start is not None and net in routed and net not in hot:
                continue
            nodes, edges, terms, k = graphs[net]
            if net in routed:
                for a, b in routed[net]:
                    for v in (a, b):
                        holders[v].discard(net)
            adj = defaultdict(list)
            for a, b in edges:
                adj[a].append(b)
                adj[b].append(a)

            def enter_cost(a, b):
                if is_cell(b) and fixed.get(b, net) != net:
                    return math.inf
                cost = W_STEP
                if is_via(a, b):
                    cost += W_VIA
                elif is_cell(b):
                    other = other_layer(b)
                    others = (holders[other] | ({fixed[other]} if other in fixed else set())) - {net}
                    if others:
                        cost += W_CROSS
                if is_cell(b):
                    cost += (price * len(holders[b] - {net}) + grudge[b]) * W_STEP
                return cost

            tree = {terms[0]["node"]}
            used = set()
            left = {t["node"] for t in terms[1:]}
            while left:
                # The search's state is a node, the heading the path came
                # into it by and, if the cell before was a corner, the
                # heading into that: enough to price a corner and to tell
                # a staircase's next corner (same diagonal) from a new one.
                # ("" for no heading: the tree, a pad, a via.)
                dist = {(v, "", ""): 0.0 for v in tree}
                prev = {}
                heap = [(0.0, v, "", "") for v in tree]
                heapq.heapify(heap)
                found = None
                while heap:
                    d, v, came, before = heapq.heappop(heap)
                    if d > dist.get((v, came, before), math.inf):
                        continue
                    if v in left:
                        found = (v, came, before)
                        break
                    for w in adj[v]:
                        out = heading(v, w)
                        corner = is_cell(v) and turns(came, out)
                        nd = d + enter_cost(v, w)
                        if corner:
                            nd += -W_CUT + (0 if before == out else W_RUN)
                        if corner and before == out and v[0] in LAYERS:
                            # A staircase's second corner: where the two cannot
                            # both be cut in full (Grid.kinked), a kink.
                            sc, so = STEP_OF[came], STEP_OF[out]
                            u = (v[1] - sc[0], v[2] - sc[1])
                            if (grid.hard(net, v[0], u, (-so[0], -so[1]), sc)
                                    or grid.hard(net, v[0], v[1:], (-sc[0], -sc[1]), so)):
                                nd += W_RUN + W_KINK
                        state = (w, out, came if corner else "")
                        if nd < dist.get(state, math.inf) and nd < math.inf:
                            dist[state] = nd
                            prev[state] = (v, came, before)
                            heapq.heappush(heap, (nd, *state))
                if found is None:
                    raise SystemExit(f"{net}: no way from its pads to {left}")
                # Back along the path to the tree.  A cell fought over for
                # long is priced beyond what a float can add a step to, and
                # there a path may loop through a cell at no cost it can
                # tell: the loop is cut out, the path going straight on from
                # the cell's first visit.
                path = [found[0]]
                state = found
                while state[0] not in tree:
                    state = prev[state]
                    if state[0] in path:
                        del path[path.index(state[0]) + 1:]
                    else:
                        path.append(state[0])
                for u, v in zip(path, path[1:]):
                    used.add((u, v) if u < v else (v, u))
                tree.update(path)
                left.discard(found[0])
            for v in tree:
                if is_cell(v):
                    holders[v].add(net)
            routed[net] = used
        contested = [v for v, nets in holders.items() if len(nets) > 1]
        if not contested:
            return routed
        for v in contested:
            grudge[v] += GRUDGE
        hot = {net for v in contested for net in holders[v]}
        if say is not None and round_ % 10 == 0:
            say(f"  round {round_}: {len(contested)} cells shared, by {', '.join(sorted(hot))}")
        # Capped far above any detour's cost, so sharing a cell is never
        # the cheaper way, and short of where the float stops telling one
        # route's steps from another's.
        price = min(price * PRICE_GROWTH, PRICE_MAX)
        rng.shuffle(order)
    return routed


def tree_flows(used: set, root, terms: set) -> dict[tuple, int]:
    """On a routed tree, how many terminals lie beyond each edge away
    from the root: the flow the solver's model carries on it."""
    adj = defaultdict(list)
    for a, b in used:
        adj[a].append(b)
        adj[b].append(a)
    order, parent = [], {root: None}
    stack = [root]
    while stack:                       # depth first, no recursion
        v = stack.pop()
        order.append(v)
        for w in adj[v]:
            if w not in parent:
                parent[w] = v
                stack.append(w)
    below = {v: int(v in terms and v != root) for v in order}
    flows = {}
    for v in reversed(order):
        if parent[v] is not None:
            flows[(parent[v], v)] = below[v]
            below[parent[v]] += below[v]
    return flows


def prune(used: set, terms: set) -> set:
    """A net's copper as a tree: an edge that closes a cycle dropped
    (the solver's flow model lets a loop carry flow round itself, which
    a patch's pinned copper outside it can force), then any dangling
    copper, an edge to a non-terminal of no other edge, trimmed, over
    and over.  Nothing is added, so the result costs no more."""
    parent: dict = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    kept = set()
    # The socket's edges first, so that a cycle through the Pi is broken
    # at a copper edge, never at the (pad, S) edge: a socket pad with
    # copper but no S edge would leave copper joining two socket pads.
    for a, b in sorted(used, key=lambda e: (e[1][0] != "S", e)):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
            kept.add((a, b))
    while True:
        degree: dict = defaultdict(int)
        for a, b in kept:
            degree[a] += 1
            degree[b] += 1
        drop = {e for e in kept if any(degree[v] == 1 and v not in terms for v in e)}
        if not drop:
            return kept
        kept -= drop


def holders_of(routed: dict[str, set]) -> dict[tuple, str]:
    """Layer node -> the net routed over it."""
    taken = {}
    for net, used in routed.items():
        for a, b in used:
            for v in (a, b):
                if is_cell(v):
                    taken[v] = net
    return taken


class Model:
    """The CP-SAT model for some of the nets, the others' copper fixed:
    the cells each may use, a path or tree per net, one net per cell per
    layer, and the objective over vias, crossings and steps.  Given a
    region (a set of cells), only the copper inside it is in question:
    each net keeps its present route outside, so the model is small
    however far the net runs."""

    def __init__(self, grid: Grid, graphs: dict, nets: list[str], fixed: dict[tuple, str],
                 warm: dict[str, set] | None, region: set | None = None) -> None:
        self.grid, self.graphs, self.nets = grid, graphs, nets
        self.model = model = cp_model.CpModel()
        self.x: dict[tuple, cp_model.IntVar] = {}
        self.e: dict[tuple, cp_model.IntVar] = {}
        cell_users: dict[tuple, list] = defaultdict(list)
        pinned_users: dict[tuple, int] = defaultdict(int)
        via_users: dict[tuple, list] = defaultdict(list)
        self.steps, self.vias, self.crossings, self.corners, self.joined, self.kinked = [], [], [], [], [], []
        hint = holders_of(warm) if warm else {}
        for net in nets:
            nodes, edges, terms, k = graphs[net]
            nodes = {v for v in nodes if not is_cell(v) or fixed.get(v) in (None, net)}
            root = terms[0]["node"]
            used = warm.get(net, set()) if warm else set()
            used_nodes = {v for ed in used for v in ed}
            pinned = set()
            if region is not None:
                # Inside the region any allowed cell; outside, only the
                # present route, and that is kept.
                nodes = ({v for v in nodes if v[1:] in region} | {v for v in used_nodes if v[1:] not in region}
                         | {t["node"] for t in terms})
                pinned = {(a, b) for a, b in used if a[1:] not in region and b[1:] not in region}
            # The kept route's own steps too: repair() starts from routes
            # that break the rules, and outside the region they stay.
            edges = {(a, b) for a, b in edges if a in nodes and b in nodes} | pinned
            flows = tree_flows(used, root, {t["node"] for t in terms}) if warm else {}
            pinned_nodes = {v for ed in pinned for v in ed}
            for v in nodes:
                self.x[(net, v)] = model.NewBoolVar(f"x[{net}]{v}")
                if is_cell(v):
                    cell_users[v].append((self.x[(net, v)], v in pinned_nodes))
                    pinned_users[v] += v in pinned_nodes
                if warm:
                    model.AddHint(self.x[(net, v)], int(v in used_nodes))
            for t in terms:
                model.Add(self.x[(net, t["node"])] == 1)
            flow_in = defaultdict(list)
            flow_out = defaultdict(list)
            ways: dict[tuple, dict[bool, list]] = defaultdict(lambda: {True: [], False: []})
            by_key: dict[tuple, cp_model.IntVar] = {}
            for a, b in sorted(edges):
                e = model.NewBoolVar(f"e[{net}]{a}-{b}")
                self.e[(net, a, b)] = e
                way = heading(a, b)
                if way:
                    for v in (a, b):
                        if is_cell(v):
                            ways[v][way in ALONG_ROW].append(e)
                if edge_key(a, b) is not None:
                    by_key[edge_key(a, b)] = e
                if (a, b) in pinned:
                    model.Add(e == 1)
                model.AddImplication(e, self.x[(net, a)])
                model.AddImplication(e, self.x[(net, b)])
                if k == 1:
                    fab = model.NewBoolVar(f"f[{net}]{a}>{b}")
                    fba = model.NewBoolVar(f"f[{net}]{b}>{a}")
                    model.Add(fab + fba == e)
                else:
                    fab = model.NewIntVar(0, k, f"f[{net}]{a}>{b}")
                    fba = model.NewIntVar(0, k, f"f[{net}]{b}>{a}")
                    model.Add(fab + fba <= k * e)
                    model.Add(fab + fba >= e)
                if warm:
                    model.AddHint(e, int((a, b) in used))
                    model.AddHint(fab, flows.get((a, b), 0))
                    model.AddHint(fba, flows.get((b, a), 0))
                flow_out[a].append(fab)
                flow_in[b].append(fab)
                flow_out[b].append(fba)
                flow_in[a].append(fba)
                self.steps.append(e)
                if is_via(a, b):
                    via_users[a[1:]].append(e)
                    self.vias.append(e)
            # A corner: a cell where a step along the row and a step
            # along the column are both the net's.  Two corners one step
            # apart that run into one diagonal: all three steps the net's.
            turned = corner_cells(used) if warm else set()
            for v, both in sorted(ways.items()):
                if both[True] and both[False]:
                    corner = model.NewBoolVar(f"corner[{net}]{v}")
                    for eh in both[True]:
                        for ev in both[False]:
                            model.Add(eh + ev - 1 <= corner)
                    if warm:
                        model.AddHint(corner, int(v in turned))
                    self.corners.append(corner)
            stepped = set(stairs(used)) if warm else set()
            for three in stairs(edges):
                if grid.kinked(net, three):
                    kink = model.NewBoolVar(f"kink[{net}]{three[0]}")
                    model.Add(sum(by_key[key] for key in three) - 2 <= kink)
                    self.kinked.append(kink)
                    continue
                join = model.NewBoolVar(f"join[{net}]{three[0]}")
                for key in three:
                    model.AddImplication(join, by_key[key])
                if warm:
                    model.AddHint(join, int(three in stepped))
                self.joined.append(join)
            tset = {t["node"] for t in terms}
            for v in nodes:
                inflow = sum(flow_in[v])
                outflow = sum(flow_out[v])
                if v == root:
                    model.Add(outflow - inflow == k)
                elif v in tset:
                    model.Add(inflow - outflow == 1)
                else:
                    model.Add(inflow == outflow)
                    model.Add(self.x[(net, v)] <= inflow)

        for cell, users in cell_users.items():
            if len(users) > 1:
                if pinned_users[cell] > 1:
                    # Two kept routes share this cell outside the region:
                    # a later patch's problem; only no third net may join.
                    free = [x for x, pinned in users if not pinned]
                    if free:
                        model.Add(sum(free) == 0)
                else:
                    model.Add(sum(x for x, _ in users) <= 1)
        for c in COLS:
            for r in ROWS:
                f_users = [x for x, _ in cell_users.get(("F", c, r), [])]
                b_users = [x for x, _ in cell_users.get(("B", c, r), [])]
                f_fixed = fixed.get(("F", c, r))
                b_fixed = fixed.get(("B", c, r))
                if f_fixed is not None and b_fixed is not None:
                    continue      # two fixed nets: a crossing or not, nothing here changes it
                if not (f_users or f_fixed) or not (b_users or b_fixed):
                    continue
                cross = model.NewBoolVar(f"cross({c},{r})")
                model.Add(sum(f_users) + int(f_fixed is not None) + sum(b_users) + int(b_fixed is not None)
                          - 1 - sum(via_users.get((c, r), [])) <= cross)
                if warm:
                    f_net = f_fixed if f_fixed is not None else hint.get(("F", c, r))
                    b_net = b_fixed if b_fixed is not None else hint.get(("B", c, r))
                    model.AddHint(cross, int(f_net is not None and b_net is not None and f_net != b_net))
                self.crossings.append(cross)
        # A corner saves W_CUT and starts a diagonal, W_RUN; one joined
        # to the corner before it starts none.
        model.Minimize(W_VIA * sum(self.vias) + W_CROSS * sum(self.crossings) + W_STEP * sum(self.steps)
                       + (W_RUN - W_CUT) * sum(self.corners) - W_RUN * sum(self.joined)
                       + W_KINK * sum(self.kinked))

    def solve(self, seconds: float, workers: int, log: bool = False) -> dict[str, set] | None:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = seconds
        solver.parameters.num_workers = workers
        solver.parameters.log_search_progress = log
        solver.parameters.random_seed = 1
        status = solver.Solve(self.model)
        self.status = solver.StatusName(status)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        self.objective = solver.ObjectiveValue()
        self.bound = solver.BestObjectiveBound()
        return {net: prune({(a, b) for (n, a, b), e in self.e.items() if n == net and solver.Value(e)},
                           {t["node"] for t in self.graphs[net][2]})
                for net in self.nets}


def score(routed: dict[str, set]) -> tuple[int, int, int, int, int]:
    """A routing's vias, crossings, steps, corners and diagonals, as the solver counts them."""
    taken = holders_of(routed)
    vias = steps = 0
    for net, used in routed.items():
        for a, b in used:
            steps += 1
            if is_via(a, b):
                vias += 1
    cross = sum(1 for (layer, c, r), net in taken.items()
                if layer == "F" and taken.get(("B", c, r)) not in (None, net))
    return (vias, cross, steps, sum(len(corner_cells(used)) for used in routed.values()),
            sum(diagonals(used, net) for net, used in routed.items()))


def cost(routed: dict[str, set]) -> int:
    vias, cross, steps, corners, runs = score(routed)
    return (W_VIA * vias + W_CROSS * cross + W_STEP * steps - W_CUT * corners + W_RUN * runs
            + W_KINK * sum(len(kinks(used, net)) for net, used in routed.items()))


def shared_cells(routed: dict[str, set]) -> dict[tuple, list[str]]:
    """Layer node -> the nets on it, for the cells with more than one."""
    holders: dict[tuple, set] = defaultdict(set)
    for net, used in routed.items():
        for a, b in used:
            for v in (a, b):
                if is_cell(v):
                    holders[v].add(net)
    return {v: sorted(nets) for v, nets in sorted(holders.items()) if len(nets) > 1}


def contested_nets(routed: dict[str, set]) -> list[str]:
    """The nets sharing a cell, from a maze routing that ran out of rounds."""
    return sorted({net for nets in shared_cells(routed).values() for net in nets})


def square(c: int, r: int, radius: int) -> set:
    """The cells within radius of (c, r), clipped to the grid."""
    return {(cc, rr) for cc in range(max(c - radius, COLS[0]), min(c + radius, COLS[-1]) + 1)
            for rr in range(max(r - radius, ROWS[0]), min(r + radius, ROWS[-1]) + 1)}


def nets_in(routed: dict[str, set], region: set) -> list[str]:
    """The nets with copper in the region, on either layer."""
    return sorted(net for net, used in routed.items()
                  if any(v[1:] in region for a, b in used for v in (a, b)))


#: resolve()'s tries for one shared cell: the patch's half-width, and
#: whether CP-SAT re-solves the patch (with how many seconds) or the maze
#: router re-negotiates its nets from scratch with the rest fixed.
RESOLVE_STEPS = (("sat", 2, 60), ("sat", 3, 60), ("sat", 4, 120), ("sat", 6, 180), ("sat", 8, 300),
                 ("sat", 12, 600), ("maze", 5, 0), ("maze", 8, 0), ("maze", 12, 0), ("maze", 20, 0))


class Unresolved(SystemExit):
    """resolve() gave up: the routing as far as it got, cells still
    shared, so that the work is not thrown away with the error."""

    def __init__(self, message: str, routed: dict[str, set]):
        super().__init__(message)
        self.routed = routed


def resolve(grid: Grid, graphs: dict, routed: dict[str, set], workers: int, seed: int, say) -> dict[str, set]:
    """A maze routing with cells still shared made legal, one shared cell
    at a time: the nets through a patch around it re-solved by CP-SAT
    with the rest fixed, or, when that finds nothing, torn up and
    negotiated again by the maze router with the rest fixed; the patch
    wider on each further try, until no cell has two nets."""
    attempts = 0
    while attempts < 60:
        shared = shared_cells(routed)
        if not shared:
            return routed
        cell, fighting = next(iter(shared.items()))
        for how, radius, seconds in RESOLVE_STEPS:
            attempts += 1
            region = square(cell[1], cell[2], radius)
            subset = nets_in(routed, region)
            others = {n: u for n, u in routed.items() if n not in subset}
            fixed = holders_of(others)
            t0 = time.time()
            if how == "sat":
                model = Model(grid, graphs, subset, fixed, {n: routed[n] for n in subset}, region)
                found = model.solve(seconds, workers)
                status = model.status
            else:
                order = list(subset)
                random.Random(seed + attempts).shuffle(order)
                try:
                    found = maze_route(grid, order, graphs, rounds=300, seed=seed + attempts, fixed=fixed)
                except SystemExit as boxed:    # a net walled in by the fixed copper
                    found, status = None, str(boxed)
                else:
                    still = shared_cells({**others, **found})
                    status = "clean" if not still else f"{len(still)} cells still shared"
                    if len(still) >= len(shared):
                        found = None
            say(f"  cell {cell} shared by {', '.join(fighting)}: {len(subset)} nets within {radius} "
                f"{'re-solved' if how == 'sat' else 're-negotiated'}, {status} in {round(time.time() - t0)} s "
                f"({len(shared)} shared cells left)")
            if found is not None:
                routed = {**others, **found}
                break
        else:
            raise Unresolved(f"cell {cell}, shared by {fighting}, could not be resolved", routed)
    raise Unresolved("the shared cells could not be resolved", routed)


def broken(routed: dict[str, set], graphs: dict, grid: Grid | None = None) -> list[tuple]:
    """The steps and vias of a routing that the rules do not allow, as
    (net, node, node): a cell that is not the net's to use (another
    net's pad too near for its width, the edge, a mounting hole's land)
    or a via where none may stand (under the silk's lettering)."""
    out = [(net, a, b) for net, used in sorted(routed.items()) for a, b in sorted(used)
           if (a, b) not in graphs[net][1]]
    return out


#: repair()'s tries for one broken step: the patch's half-width and how
#: long CP-SAT gets.
REPAIR_STEPS = ((2, 30), (3, 60), (4, 60), (6, 120), (8, 180), (12, 300))


def repair(grid: Grid, graphs: dict, routed: dict[str, set], workers: int, say) -> dict[str, set]:
    """A routing made for other rules (--resume from an older
    routes.json) made legal under these, one broken step at a time: the
    nets through a patch around it re-solved by CP-SAT with the rest
    kept, the patch wider on each further try.  Inside the patch only
    what the rules allow is on offer, so what comes back is legal there."""
    while True:
        bad = broken(routed, graphs, grid)
        if not bad:
            return routed
        net, a, b = bad[0]
        cell = a if is_cell(a) else b
        for radius, seconds in REPAIR_STEPS:
            region = square(cell[1], cell[2], radius)
            subset = nets_in(routed, region)
            others = {n: u for n, u in routed.items() if n not in subset}
            t0 = time.time()
            model = Model(grid, graphs, subset, holders_of(others), {n: routed[n] for n in subset}, region)
            found = model.solve(seconds, workers)
            left = None if found is None else len(broken({**others, **found}, graphs, grid))
            say(f"  {net} {a}-{b} against the rules: {len(subset)} nets within {radius} re-solved, {model.status} "
                f"in {round(time.time() - t0)} s ({len(bad)} broken steps before, {left} after)")
            if found is not None and left < len(bad):
                routed = {**others, **found}
                break
        else:
            raise SystemExit(f"{net} {a}-{b} could not be repaired")


def straighten(grid: Grid, graphs: dict, routed: dict[str, set], say) -> dict[str, set]:
    """Each net in turn taken up and laid again from end to end by the
    maze router's search, every other net's copper fixed: for a net of
    two pads that is its cheapest route as the objective counts it (the
    shortest drawn, fewest turns), which a patch-sized search cannot see
    for a track longer than the patch.  Kept when the whole routing
    costs less; round and round until a pass changes nothing."""
    before = cost(routed)
    changed = True
    while changed:
        changed = False
        for net in sorted(routed):
            others = {n: u for n, u in routed.items() if n != net}
            try:
                found = maze_route(grid, [net], graphs, rounds=1, fixed=holders_of(others))
            except SystemExit:
                continue
            candidate = {**others, net: prune(found[net], {t["node"] for t in graphs[net][2]})}
            if not shared_cells(candidate) and cost(candidate) < cost(routed):
                routed = candidate
                changed = True
    if cost(routed) < before:
        say(f"  straightened: objective {before} -> {cost(routed)}")
    return routed


def shape_cost(used: set, net: str) -> int:
    """A net's copper as the objective counts its drawing: steps, corners cut, diagonals, kinks."""
    return (W_STEP * len(used) - W_CUT * len(corner_cells(used)) + W_RUN * diagonals(used, net)
            + W_KINK * len(kinks(used, net)))


def chains(used: set, stops: set = frozenset()) -> list[list]:
    """A net's tracks as runs of cells, each from one end, branch, pad
    or via to the next, with nothing but track between; a cell in stops
    (a pad that sits on a cell) ends a run too."""
    adj: dict[tuple, set] = defaultdict(set)
    degree: dict[tuple, int] = defaultdict(int)
    for a, b in used:
        degree[a] += 1
        degree[b] += 1
        if heading(a, b) and is_cell(a) and is_cell(b):
            adj[a].add(b)
            adj[b].add(a)
    through = lambda v: degree[v] == 2 and len(adj[v]) == 2 and v not in stops
    seen, out = set(), []
    for start in sorted(adj):
        if through(start):
            continue
        for nxt in sorted(adj[start]):
            if (start, nxt) in seen:
                continue
            path = [start, nxt]
            while through(path[-1]):
                path.append(next(v for v in adj[path[-1]] if v != path[-2]))
            seen.update(((path[0], path[1]), (path[-1], path[-2])))
            out.append(path)
    return out


def one_diagonal(nx: int, ny: int, hx: str, hy: str) -> set[tuple]:
    """The ways to go nx steps hx and ny steps hy on a single diagonal:
    straight, staircase, straight, the straight shared out between the
    two ends every way."""
    k, extra, longer = min(nx, ny), abs(nx - ny), hx if nx > ny else hy
    out = set()
    for a in range(extra + 1):
        for first, second in ((hx, hy), (hy, hx)):
            out.add((longer,) * a + (first, second) * k + (longer,) * (extra - a))
    return out


def jogs(routed: dict[str, set], graphs: dict) -> list[dict]:
    """The stretches of track drawn with more turns than their two ends
    need.  A stretch that only ever steps two ways (say east and north)
    is as short as it gets on one diagonal with the rest straight; drawn
    any other way it has a jog.  For each such stretch, the shortest
    first and none that contains another: the net, its cells, and what
    how many diagonals it is drawn with now, and what
    drawing it on one diagonal would take: "free" with the cells to use
    when nothing is in the way (the search missed it), else the other
    nets in the way ("nets": they must move too), else "rules" alone (a
    pad, the edge, a hole: the jog is forced)."""
    holders = holders_of(routed)
    out = []
    for net, used in sorted(routed.items()):
        allowed = graphs[net][1]
        own = {v for e in used for v in e}
        now = shape_cost(used, net)
        for path in chains(used, {t["node"] for t in graphs[net][2]}):
            heads = [heading(a, b) for a, b in zip(path, path[1:])]
            flagged: list[tuple[int, int]] = []
            corners_seen: list[tuple[int, int]] = []
            for length in range(3, len(heads) + 1):
                for i in range(len(heads) - length + 1):
                    j = i + length
                    win = heads[i:j]
                    ways = set(win)
                    if len(ways) != 2 or len({w in ALONG_ROW for w in ways}) != 2:
                        continue
                    turns_at = [k for k in range(1, len(win)) if win[k] != win[k - 1]]
                    runs = sum(1 for n, k in enumerate(turns_at) if n == 0 or k - turns_at[n - 1] > 1)
                    # A stretch on two diagonals or more is a jog whatever
                    # corner inside it could be cut wider; one on a single
                    # diagonal is only that corner.
                    seen = flagged if runs > 1 else corners_seen
                    if any(i <= a and b <= j for a, b in seen):
                        continue
                    hx, hy = sorted(ways, key=lambda w: w not in ALONG_ROW)
                    inner = set(path[i + 1:j])
                    rest = {e for e in used if not (e[0] in inner or e[1] in inner)
                            and e not in {(min(a, b), max(a, b)) for a, b in zip(path[i:j + 1], path[i + 1:j + 1])}}
                    best = None
                    blockers: set[str] = set()
                    better = False
                    for cand in sorted(one_diagonal(win.count(hx), win.count(hy), hx, hy)):
                        if list(cand) == win:
                            continue
                        cells, v, why = [path[i]], path[i], set()
                        for h in cand:
                            w = (v[0], v[1] + STEP_OF[h][0], v[2] + STEP_OF[h][1])
                            if (v, w) not in allowed and (w, v) not in allowed:
                                why.add("rules")
                            elif holders.get(w) not in (None, net):
                                why.add(holders[w])
                            elif w in own and w not in inner and w != path[j]:
                                why.add("rules")
                            cells.append(w)
                            v = w
                        new = rest | {(min(a, b), max(a, b)) for a, b in zip(cells, cells[1:])}
                        if shape_cost(new, net) >= now:
                            continue
                        better = True
                        if not why:
                            best = cells
                            break
                        if "rules" not in why:
                            blockers |= why
                    if not better:
                        continue
                    seen.append((i, j))
                    out.append({"net": net, "cells": path[i:j + 1],
                                "diagonals": runs,
                                "fix": "free" if best else "nets" if blockers else "rules",
                                "to": best, "nets": sorted(blockers)})
    return out


def untangle(grid: Grid, graphs: dict, routed: dict[str, set], workers: int, say, seconds: float = 30.0) -> dict[str, set]:
    """Every jog the rules do not force, taken out: one whose straighter
    cells are free is simply redrawn; one with other nets in the way
    (tracks side by side, each jogging round the next) has the patch
    about it re-solved by CP-SAT with all its nets free to move
    together.  Pass after pass over them all, until one takes none out."""
    tried: set[tuple] = set()
    gained = False
    while True:
        found = [j for j in jogs(routed, graphs) if j["fix"] == "free" or (j["fix"] == "nets" and j["diagonals"] > 1)]
        todo = [j for j in found if (j["net"], tuple(j["cells"])) not in tried]
        if not todo:
            if not gained:
                return routed
            tried.clear()
            gained = False
            continue
        j = todo[0]
        tried.add((j["net"], tuple(j["cells"])))
        before = cost(routed)
        if j["fix"] == "free":
            inner = set(j["cells"][1:-1])
            old = {(min(a, b), max(a, b)) for a, b in zip(j["cells"], j["cells"][1:])}
            kept = {e for e in routed[j["net"]] if e not in old and not (e[0] in inner or e[1] in inner)}
            candidate = {**routed, j["net"]: kept | {(min(a, b), max(a, b)) for a, b in zip(j["to"], j["to"][1:])}}
            status = "redrawn"
        else:
            cs = [v[1] for v in j["cells"]]
            rs = [v[2] for v in j["cells"]]
            region = {(c, r) for c in range(min(cs) - 3, max(cs) + 4) for r in range(min(rs) - 3, max(rs) + 4)}
            subset = nets_in(routed, region)
            others = {n: u for n, u in routed.items() if n not in subset}
            model = Model(grid, graphs, subset, holders_of(others), {n: routed[n] for n in subset}, region)
            got = model.solve(seconds, workers)
            if got is None:
                say(f"  jog on {j['net']} {j['cells'][0]}..{j['cells'][-1]}: {len(subset)} nets, {model.status}")
                continue
            candidate = {**others, **got}
            status = f"{len(subset)} nets re-solved, {model.status}"
        if cost(candidate) >= before:
            say(f"  jog on {j['net']} {j['cells'][0]}..{j['cells'][-1]}: {status}, no better")
        if cost(candidate) < before and not shared_cells(candidate):
            routed = candidate
            gained = True
            say(f"  jog on {j['net']} {j['cells'][0]}..{j['cells'][-1]}: {status}, objective {before} -> {cost(routed)}, "
                f"{len([x for x in jogs(routed, graphs) if x['fix'] == 'free' or (x['fix'] == 'nets' and x['diagonals'] > 1)])} left")


def improve(grid: Grid, graphs: dict, routed: dict[str, set], seconds: float, workers: int, seed: int, say,
            save=None) -> dict[str, set]:
    """Large-neighbourhood search: a patch of the board around a random
    point on a random net's route, re-solved by CP-SAT with the rest
    fixed, kept when no worse; for as long as the time allows.  The best
    so far goes to save() once a minute, so that a search cut short has
    still left its routes to --resume from."""
    rng = random.Random(seed)
    nets = sorted(routed)
    t0 = time.time()
    rounds = better = 0
    saved = time.time()
    routed = straighten(grid, graphs, routed, say)
    while time.time() - t0 < seconds:
        rounds += 1
        if rounds % STRAIGHTEN_EVERY == 0:
            routed = straighten(grid, graphs, routed, say)
        pick = rng.choice(nets)
        a, b = rng.choice(sorted(routed[pick]))
        region = square(a[1], a[2], LNS_RADIUS)
        subset = nets_in(routed, region)
        fixed = holders_of({n: u for n, u in routed.items() if n not in subset})
        before = cost(routed)
        found = Model(grid, graphs, subset, fixed, {n: routed[n] for n in subset}, region).solve(
            min(LNS_SECONDS, max(1.0, seconds - (time.time() - t0))), workers)
        if found is None:
            continue
        candidate = {**{n: u for n, u in routed.items() if n not in subset}, **found}
        after = cost(candidate)
        if after < before:
            better += 1
            say(f"  round {rounds}: {len(subset)} nets around {a[1:]} re-solved, objective {before} -> {after}")
        if after <= before:
            routed = candidate
        if save is not None and after < before and time.time() - saved > SAVE_EVERY:
            save(routed)
            saved = time.time()
    routed = straighten(grid, graphs, routed, say)
    routed = untangle(grid, graphs, routed, workers, say)
    routed = straighten(grid, graphs, routed, say)
    if save is not None:
        save(routed)
    say(f"{rounds} patches tried, {better} improved, in {round(time.time() - t0)} s")
    return routed


def warm_start(grid: Grid, graphs: dict, tries: int, seed: int, say) -> tuple[dict[str, set], list[str]]:
    """The best maze routing of several net orders: the two-pad nets
    longest first, then the rest, and shuffles of that.  One with cells
    still shared is returned if none is clean, for resolve()."""
    nets = sorted(grid.terminals)

    def span(net):
        pads = pad_nodes_of(graphs[net][2])
        return max(abs(a[1] - b[1]) + abs(a[2] - b[2]) for a in pads for b in pads)

    two = sorted((n for n in nets if graphs[n][3] == 1), key=span, reverse=True)
    rest = sorted((n for n in nets if graphs[n][3] > 1), key=lambda n: len(graphs[n][2]))
    rng = random.Random(seed)
    best = None
    for i in range(tries):
        order = two + rest
        if i:
            order = two[:]
            rng.shuffle(order)
            order += rest
        routed = maze_route(grid, order, graphs, seed=seed + i)
        shared = len(shared_cells(routed))
        key = (shared, cost(routed))
        say(f"maze order {i}: {shared} cells shared, objective {cost(routed)}")
        if best is None or key < best[0]:
            best = (key, routed, order)
        if shared == 0:
            break
    return best[1], best[2]


def load_routes(routes: dict, grid: Grid) -> dict[str, set]:
    """A routes.json read back as the routing it came from, to improve on."""
    routed: dict[str, set] = defaultdict(set)

    def node(layer, x, y, power=False):
        c, r, off = nearest(x, y)
        if power and off > ON_GRID:           # on one of the power nets' own lines
            for rr in (r, *POWER_ROW_Y):
                px, py = cell_xy(c, rr, True)
                if math.hypot(x - px, y - py) <= ON_GRID:
                    r, off = rr, 0.0
        if off > ON_GRID:
            return None                       # a stub's end on an off-grid pad
        return ("P", c, r) if (c, r) in grid.pad_cells else (layer, c, r)

    for track in routes["tracks"]:
        pts = [node(track["layer"], *pt, is_power(track["net"])) for pt in track["points"]]
        for a, b in zip(pts, pts[1:]):
            if a is None or b is None:
                continue
            dc = (b[1] > a[1]) - (b[1] < a[1])
            dr = (b[2] > a[2]) - (b[2] < a[2])
            c, r = a[1], a[2]
            while (c, r) != (b[1], b[2]):
                u = ("P", c, r) if (c, r) in grid.pad_cells else (track["layer"], c, r)
                c, r = c + dc, r + dr
                v = ("P", c, r) if (c, r) in grid.pad_cells else (track["layer"], c, r)
                routed[track["net"]].add((u, v) if u < v else (v, u))
    for via in routes["vias"]:
        c, r, _ = nearest(via["x"], via["y"])
        routed[via["net"]].add((("B", c, r), ("F", c, r)))
    # The socket node's edges: to each socket pad the copper reaches.
    for net, terms in grid.terminals.items():
        for t in terms:
            if t["node"][0] == "S":
                reached = {v for a, b in routed.get(net, ()) for v in (a, b)}
                for pad in t["pads"]:
                    if pad in reached:
                        routed[net].add((pad, t["node"]))
    return dict(routed)


def check_joined(routed: dict[str, set], grid: Grid) -> None:
    """Every net's copper joins all its terminals: the last word before
    routes are written, whatever the searches above did."""
    for net, terms in grid.terminals.items():
        parent: dict = {}

        def find(a):
            while parent.setdefault(a, a) != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for a, b in routed.get(net, ()):
            parent[find(a)] = find(b)
        if len({find(t["node"]) for t in terms}) != 1:
            raise SystemExit(f"{net}: its route does not join its pads")


def node_xy(node, grid: Grid, net: str = "") -> tuple[float, float]:
    if node[0] == "P":
        pad = grid.pad_cells[node[1:]]
        return pad["x"], pad["y"]
    return cell_xy(node[1], node[2], is_power(net))


def emit(routed: dict[str, set], grid: Grid) -> dict:
    """The used edges as tracks, merged where they run straight on, plus
    the vias and the stubs from off-cell SMD pads."""
    tracks = []
    vias = []
    for net, used in routed.items():
        by_layer: dict[str, set] = {"F": set(), "B": set()}
        for a, b in used:
            if is_via(a, b):
                x, y = node_xy(a, grid, net)
                vias.append({"net": net, "x": round(x, 3), "y": round(y, 3), "size": VIA, "drill": VIA_DRILL})
                continue
            if a[0] == "S" or b[0] == "S":
                continue       # the socket node's edges are the Pi's copper
            layer = a[0] if a[0] != "P" else b[0]
            if layer == "P":   # pad to pad: neighbouring holes of one net; copper on both layers, draw on F
                layer = "F"
            by_layer[layer].add((a, b))
        for layer, segs in by_layer.items():
            # Chains: walk from nodes of odd degree or any node, merging collinear steps.
            adj = defaultdict(list)
            for a, b in segs:
                adj[a].append(b)
                adj[b].append(a)
            left = set(segs)
            while left:
                starts = [v for v in adj if any(((v, w) if v < w else (w, v)) in left for w in adj[v]) and len(adj[v]) != 2]
                a, b = next(iter(sorted(left))) if not starts else (sorted(starts)[0], None)
                if b is None:
                    b = next(w for w in adj[a] if ((a, w) if a < w else (w, a)) in left)
                points = [node_xy(a, grid, net), node_xy(b, grid, net)]
                left.discard((a, b) if a < b else (b, a))
                prev, cur = a, b
                while True:
                    nxt = [w for w in adj[cur] if w != prev and ((cur, w) if cur < w else (w, cur)) in left]
                    if len(nxt) != 1 or len(adj[cur]) != 2:
                        break
                    w = nxt[0]
                    left.discard((cur, w) if cur < w else (w, cur))
                    x, y = node_xy(w, grid, net)
                    (x0, y0), (x1, y1) = points[-2], points[-1]
                    if (abs(x0 - x1) < 1e-9 and abs(x1 - x) < 1e-9) or (abs(y0 - y1) < 1e-9 and abs(y1 - y) < 1e-9):
                        points[-1] = (x, y)
                    else:
                        points.append((x, y))
                    prev, cur = cur, w
                tracks.append({"net": net, "layer": layer, "width": width_of(net),
                               "points": [[round(x, 3), round(y, 3)] for x, y in points]})
        for t in grid.terminals[net]:
            if t["layer"] is not None:
                x, y = node_xy(t["node"], grid, net)
                if abs(x - t["x"]) > 1e-6 or abs(y - t["y"]) > 1e-6:
                    tracks.append({"net": net, "layer": t["layer"], "width": width_of(net),
                                   "points": [[round(t["x"], 3), round(t["y"], 3)], [round(x, 3), round(y, 3)]]})
    tracks.sort(key=lambda t: (t["net"], t["layer"], t["points"]))
    vias.sort(key=lambda v: (v["net"], v["x"], v["y"]))
    return {"tracks": tracks, "vias": vias}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pads", type=Path, default=ROOT / "tmp/pads.json")
    ap.add_argument("--out", type=Path, default=ROOT / "routes.json")
    ap.add_argument("--seconds", type=float, default=600.0, help="how long the improvement search runs")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--tries", type=int, default=4, help="maze routing orders to start from")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--resume", type=Path, help="a routes.json to improve on instead of routing afresh")
    ap.add_argument("--rounds", type=int, default=150, help="with --resume: negotiation rounds for the nets laid again")
    ap.add_argument("--again", default="", help="with --resume: nets to take up and lay again, comma separated")
    args = ap.parse_args()
    say = lambda msg: print(msg, flush=True)
    grid = Grid(json.loads(args.pads.read_text()))
    graphs = {net: net_graph(grid, net) for net in sorted(grid.terminals)}
    t0 = time.time()

    def resolved(routed: dict[str, set]) -> dict[str, set]:
        """resolve(), and when it gives up what it had, written beside
        --out as *.partial.json: region re-solves and --resume take it."""
        try:
            return resolve(grid, graphs, routed, args.workers, args.seed, say)
        except Unresolved as gave_up:
            partial = emit(gave_up.routed, grid)
            partial["stats"] = {"maze": {"order": order}}
            path = args.out.with_suffix(".partial.json")
            path.write_text(json.dumps(partial, indent=1) + "\n")
            say(f"wrote {path}: {len(shared_cells(gave_up.routed))} cells still shared")
            raise

    if args.resume:
        routed = load_routes(json.loads(args.resume.read_text()), grid)
        order = json.loads(args.resume.read_text())["stats"]["maze"]["order"]
        if set(routed) != set(grid.terminals):
            raise SystemExit(f"{args.resume} does not match the pads")
        # Nets on one cell (two tracks laid by hand closer than the grid
        # allows, though DRC may pass them) are laid again like the rest.
        again = set(filter(None, args.again.split(",")))
        if again - set(routed):
            raise SystemExit(f"--again names no net of the board: {sorted(again - set(routed))}")
        bad = sorted({net for net, _, _ in broken(routed, graphs)} | set(contested_nets(routed)) | again)
        if bad:
            # Routes made for other rules: the nets that break these are
            # taken up and laid again, the rest moving only where they
            # must make room.
            say(f"{', '.join(bad)} laid again")
            power_first = sorted(order, key=lambda n: (not is_power(n), order.index(n)))
            routed = maze_route(grid, power_first, graphs, rounds=args.rounds, seed=args.seed,
                                start={n: u for n, u in routed.items() if n not in bad}, say=say)
            say(f"  {len(shared_cells(routed))} cells shared after: {sorted(shared_cells(routed).items())}")
            routed = resolved(routed)
        routed = repair(grid, graphs, routed, args.workers, say)
    else:
        routed, order = warm_start(grid, graphs, args.tries, args.seed, say)
        routed = resolved(routed)
    maze = score(routed)
    say(f"{'resumed' if args.resume else 'maze'} routing: {maze[0]} vias, {maze[1]} crossings, {maze[2]} steps, {maze[3]} corners in {maze[4]} diagonals (objective {cost(routed)})")

    def write(routed: dict[str, set]) -> dict:
        check_joined(routed, grid)
        vias, cross, steps, corners, runs = score(routed)
        routes = emit(routed, grid)
        routes["grid"] = {"col0": COL0, "row0": ROW0, "pitch": PITCH}
        routes["rules"] = {"track": TRACK, "power_track": POWER_TRACK, "via": VIA, "via_drill": VIA_DRILL,
                           "clearance": CLEARANCE, "silk_via": SILK_VIA}
        routes["weights"] = {"via": W_VIA, "crossing": W_CROSS, "step": W_STEP, "corner_cut": -W_CUT, "diagonal": W_RUN}
        routes["stats"] = {"vias": vias, "crossings": cross, "steps": steps, "corners": corners, "diagonals": runs,
                           "objective": cost(routed),
                           "nets": len(routed), "seconds": round(time.time() - t0),
                           "maze": {"vias": maze[0], "crossings": maze[1], "steps": maze[2], "corners": maze[3],
                                    "diagonals": maze[4], "order": order}}
        args.out.write_text(json.dumps(routes, indent=1) + "\n")
        return routes

    write(routed)
    routed = improve(grid, graphs, routed, args.seconds, args.workers, args.seed, say, write)
    routes = write(routed)
    vias, cross, steps, corners, runs = score(routed)
    say(f"wrote {args.out}: {len(routed)} nets, {vias} vias, {cross} crossings, {steps} steps, {corners} corners in {runs} diagonals "
        f"(objective {cost(routed)}); {len(routes['tracks'])} tracks, {round(time.time() - t0)} s")


if __name__ == "__main__":
    main()
