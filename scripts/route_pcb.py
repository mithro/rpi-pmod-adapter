#!/usr/bin/env python3
"""Route the board: every net's tracks and vias, chosen by a SAT solver.

The copper runs on a 1.27 mm grid, half the 2.54 pitch of the socket and
the plugs, so that a track fits between two neighbouring holes: column
c is at x' 1.44 + 1.27 c (J2's pad 1 is column 4, the socket's pin 39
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
minimises, in this order of weight, the vias, the crossings (a cell
carrying two different nets, one on each layer) and the copper's
length.

OR-tools' CP-SAT solver picks the routes, a patch of the board at a
time: a model of all the nets at once has no answer in reasonable
time.  A maze router goes first (every net by Dijkstra over the cells,
costed as the solver costs them, over and over with the others in
place, a cell two nets want priced ever higher until they part:
negotiated congestion, as PathFinder) and leaves at most a few cells
still shared; CP-SAT re-solves the copper in a small square around
each such cell with the rest fixed, which makes the routing legal; then
it keeps re-solving random patches, keeping each result that is no
worse, for as long as it is given.  The pads it routes between come
from tmp/pads.json, which scripts/make_pcb.py writes; the routes go to
routes.json, which make_pcb.py reads back onto the board.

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

ROOT = Path(__file__).resolve().parent.parent

#: The grid, tab frame.
COL0, ROW0, PITCH = 1.44, 5.40, 1.27
COLS = range(0, 51)
ROWS = range(-3, 19)
#: The rules, mm: the track and via sizes, the copper clearance, the
#: clearance to the board's edge and to a plain hole.
TRACK = 0.25
VIA, VIA_DRILL = 0.6, 0.3
CLEARANCE = 0.2
EDGE_CLEARANCE = 0.5
HOLE_CLEARANCE = 0.25
MARGIN = 0.025   # on top of every clearance, so a rounded coordinate still passes DRC
#: A pad is on its cell if its centre is within this of the cell's.
ON_GRID = 0.15
#: An SMD pad may sit this far off its cell and reach it by a stub.
STUB = 0.7
#: The socket: its pads of one net are joined on the Pi, not here.
SOCKET = "J1"
#: How many columns beyond its pads' span a two-pad net may wander.
WANDER = 8
#: The objective's weights: a via, a crossing, a grid step of track.
W_VIA, W_CROSS, W_STEP = 100, 10, 1
#: The searches over a patch of the board with the rest fixed: the
#: patch's half-width in cells for the improvement search, and how long
#: each solve gets.
LNS_RADIUS, LNS_SECONDS = 3, 20.0
#: The maze router's negotiation: a contested cell's first price (in
#: steps, per other net on it), its growth per round, and the grudge a
#: contested cell gains per round; neither has a ceiling, so a cell
#: fought over for long becomes dearer than any detour or via, and
#: the only cells still shared at the end are ones with no way around.
PRICE0, PRICE_GROWTH, GRUDGE = 0.5, 1.1, 1.0
#: How many rounds the maze router negotiates before resolve() takes over.
MAZE_ROUNDS = 500

LAYERS = ("F", "B")


def gx(c: int) -> float:
    return COL0 + PITCH * c


def gy(r: int) -> float:
    return ROW0 + PITCH * r


def nearest(x: float, y: float) -> tuple[int, int, float]:
    """The grid cell nearest a point and how far the point is from it."""
    c = round((x - COL0) / PITCH)
    r = round((y - ROW0) / PITCH)
    return c, r, math.hypot(x - gx(c), y - gy(r))


def edge_distance(x: float, y: float, outline) -> float:
    """How far inside the board's outline a point is: the rectangle's
    sides, or the corner arc where the point is in a corner's square."""
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    d = min(x - x0, x1 - x, y - y0, y1 - y)
    for cx, cy, radius in outline:
        ax = cx + radius if cx == x0 else cx - radius
        ay = cy + radius if cy == y0 else cy - radius
        if (x - ax) * (ax - cx) >= 0 or (y - ay) * (ay - cy) >= 0:
            continue   # not in this corner's square
        d = min(d, radius - math.hypot(x - ax, y - ay))
    return d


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
        self.no_via: set[tuple[int, int]] = set()
        self.track_ok: set[tuple[str, int, int]] = set()
        self.terminals: dict[str, list[dict]] = defaultdict(list)   # net -> pad terminals
        self.pad_cells: dict[tuple[int, int], dict] = {}            # THT pad cells

        for c in COLS:
            for r in ROWS:
                d = edge_distance(gx(c), gy(r), self.outline)
                if d < EDGE_CLEARANCE + TRACK / 2 + MARGIN:
                    for layer in LAYERS:
                        self.reserved[(layer, c, r)] = ""
                if d < EDGE_CLEARANCE + VIA / 2 + MARGIN:
                    self.no_via.add((c, r))

        for pad in data["pads"]:
            self.add_pad(pad)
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
        tht = pad["drill"] > 0 and len(pad["layers"]) == 2
        c, r, off = nearest(pad["x"], pad["y"])
        if net and tht:
            if off > ON_GRID:
                raise SystemExit(f"{pad['ref']} pad {pad['pad']} is {off:.2f} off the grid")
            self.pad_cells[(c, r)] = pad
            self.terminals[net].append({"node": ("P", c, r), "x": pad["x"], "y": pad["y"], "layer": None,
                                        "ref": pad["ref"], "pad": pad["pad"]})
        elif net:
            if off > STUB:
                raise SystemExit(f"{pad['ref']} pad {pad['pad']} is {off:.2f} from a cell, past a stub's reach")
            (layer,) = pad["layers"]
            self.terminals[net].append({"node": (layer, c, r), "x": pad["x"], "y": pad["y"], "layer": layer,
                                        "ref": pad["ref"], "pad": pad["pad"]})
        # Cells a track could not sit in without touching the pad's copper
        # are the pad's net's alone; a hole keeps its clearance from both
        # layers; a via needs more room than a track.
        reach_t = CLEARANCE + TRACK / 2 + MARGIN
        reach_v = CLEARANCE + VIA / 2 + MARGIN
        hole = pad["drill"] / 2 + HOLE_CLEARANCE + MARGIN if pad["drill"] > 0 else 0
        for cc in COLS:
            for rr in ROWS:
                dx = abs(gx(cc) - pad["x"])
                dy = abs(gy(rr) - pad["y"])
                near_track = dx < hx + reach_t and dy < hy + reach_t
                near_via = dx < hx + reach_v and dy < hy + reach_v
                dist = math.hypot(dx, dy)
                if near_track or dist < hole + TRACK / 2:
                    for layer in (LAYERS if tht or not net or pad["drill"] > 0 else pad["layers"]):
                        key = (layer, cc, rr)
                        if key in self.reserved and self.reserved[key] != net:
                            self.reserved[key] = ""       # two different claims: nobody's
                        else:
                            self.reserved[key] = net
                if near_via or dist < hole + VIA / 2:
                    self.no_via.add((cc, rr))


    def allowed(self, net: str, layer: str, c: int, r: int) -> bool:
        if (c, r) in self.pad_cells:
            return False     # a through-hole pad's cell is the pad's, on both layers
        owner = self.reserved.get((layer, c, r))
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

    edges = set()
    for layer in LAYERS:
        for c in COLS:
            for r in ROWS:
                a = layer_node(layer, c, r)
                if a is None:
                    continue
                for dc, dr in ((1, 0), (0, 1)):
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


def other_layer(node):
    return (("B" if node[0] == "F" else "F"), node[1], node[2])


def maze_route(grid: Grid, order: list[str], graphs: dict, rounds: int = MAZE_ROUNDS, seed: int = 0,
               fixed: dict[tuple, str] | None = None) -> dict[str, set]:
    """Every net by Dijkstra, costed as the solver costs it, over and over
    with the others in place: a cell another net holds may be taken at a
    price that rises each round, and a cell fought over keeps a grudge,
    until no cell has two nets (negotiated congestion, as PathFinder).
    Each pad joins the net's tree by the cheapest path.  When the rounds
    run out some cells may still be shared: resolve() settles them.
    Cells in `fixed` (layer node -> net) are other, settled nets' copper:
    not for taking at any price."""
    fixed = fixed or {}
    holders: dict[tuple, set] = defaultdict(set)     # layer node -> nets on it
    routed: dict[str, set] = {}
    grudge: dict[tuple, float] = defaultdict(float)
    price = PRICE0
    rng = random.Random(seed)
    order = list(order)
    for _ in range(rounds):
        for net in order:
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
                dist = {v: 0.0 for v in tree}
                prev = {}
                heap = [(0.0, v) for v in tree]
                heapq.heapify(heap)
                found = None
                while heap:
                    d, v = heapq.heappop(heap)
                    if d > dist.get(v, math.inf):
                        continue
                    if v in left:
                        found = v
                        break
                    for w in adj[v]:
                        nd = d + enter_cost(v, w)
                        if nd < dist.get(w, math.inf) and nd < math.inf:
                            dist[w] = nd
                            prev[w] = v
                            heapq.heappush(heap, (nd, w))
                if found is None:
                    raise SystemExit(f"{net}: no way from its pads to {left}")
                v = found
                while v not in tree:
                    u = prev[v]
                    used.add((u, v) if u < v else (v, u))
                    tree.add(v)
                    v = u
                left.discard(found)
            for v in tree:
                if is_cell(v):
                    holders[v].add(net)
            routed[net] = used
        contested = [v for v, nets in holders.items() if len(nets) > 1]
        if not contested:
            return routed
        for v in contested:
            grudge[v] += GRUDGE
        price *= PRICE_GROWTH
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
        self.steps, self.vias, self.crossings = [], [], []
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
            edges = {(a, b) for a, b in edges if a in nodes and b in nodes}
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
            for a, b in sorted(edges):
                e = model.NewBoolVar(f"e[{net}]{a}-{b}")
                self.e[(net, a, b)] = e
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
        model.Minimize(W_VIA * sum(self.vias) + W_CROSS * sum(self.crossings) + W_STEP * sum(self.steps))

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


def score(routed: dict[str, set]) -> tuple[int, int, int]:
    """A routing's vias, crossings and steps, as the solver counts them."""
    taken = holders_of(routed)
    vias = steps = 0
    for net, used in routed.items():
        for a, b in used:
            steps += 1
            if is_via(a, b):
                vias += 1
    cross = sum(1 for (layer, c, r), net in taken.items()
                if layer == "F" and taken.get(("B", c, r)) not in (None, net))
    return vias, cross, steps


def cost(routed: dict[str, set]) -> int:
    vias, cross, steps = score(routed)
    return W_VIA * vias + W_CROSS * cross + W_STEP * steps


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
RESOLVE_STEPS = (("sat", 2, 60), ("sat", 3, 60), ("maze", 3, 0), ("maze", 5, 0), ("maze", 8, 0),
                 ("sat", 4, 180), ("maze", 12, 0), ("maze", 20, 0))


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
            raise SystemExit(f"cell {cell}, shared by {fighting}, could not be resolved")
    raise SystemExit("the shared cells could not be resolved")


def improve(grid: Grid, graphs: dict, routed: dict[str, set], seconds: float, workers: int, seed: int, say) -> dict[str, set]:
    """Large-neighbourhood search: a patch of the board around a random
    point on a random net's route, re-solved by CP-SAT with the rest
    fixed, kept when no worse; for as long as the time allows."""
    rng = random.Random(seed)
    nets = sorted(routed)
    t0 = time.time()
    rounds = better = 0
    while time.time() - t0 < seconds:
        rounds += 1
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

    def node(layer, x, y):
        c, r, off = nearest(x, y)
        if off > ON_GRID:
            return None                       # a stub's end on an off-grid pad
        return ("P", c, r) if (c, r) in grid.pad_cells else (layer, c, r)

    for track in routes["tracks"]:
        pts = [node(track["layer"], *pt) for pt in track["points"]]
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


def node_xy(node, grid: Grid) -> tuple[float, float]:
    if node[0] == "P":
        pad = grid.pad_cells[node[1:]]
        return pad["x"], pad["y"]
    return gx(node[1]), gy(node[2])


def emit(routed: dict[str, set], grid: Grid) -> dict:
    """The used edges as tracks, merged where they run straight on, plus
    the vias and the stubs from off-cell SMD pads."""
    tracks = []
    vias = []
    for net, used in routed.items():
        by_layer: dict[str, set] = {"F": set(), "B": set()}
        for a, b in used:
            if is_via(a, b):
                x, y = node_xy(a, grid)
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
                points = [node_xy(a, grid), node_xy(b, grid)]
                left.discard((a, b) if a < b else (b, a))
                prev, cur = a, b
                while True:
                    nxt = [w for w in adj[cur] if w != prev and ((cur, w) if cur < w else (w, cur)) in left]
                    if len(nxt) != 1 or len(adj[cur]) != 2:
                        break
                    w = nxt[0]
                    left.discard((cur, w) if cur < w else (w, cur))
                    x, y = node_xy(w, grid)
                    (x0, y0), (x1, y1) = points[-2], points[-1]
                    if (abs(x0 - x1) < 1e-9 and abs(x1 - x) < 1e-9) or (abs(y0 - y1) < 1e-9 and abs(y1 - y) < 1e-9):
                        points[-1] = (x, y)
                    else:
                        points.append((x, y))
                    prev, cur = cur, w
                tracks.append({"net": net, "layer": layer, "width": TRACK,
                               "points": [[round(x, 3), round(y, 3)] for x, y in points]})
        for t in grid.terminals[net]:
            if t["layer"] is not None:
                x, y = node_xy(t["node"], grid)
                if abs(x - t["x"]) > 1e-6 or abs(y - t["y"]) > 1e-6:
                    tracks.append({"net": net, "layer": t["layer"], "width": TRACK,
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
    args = ap.parse_args()
    say = lambda msg: print(msg, flush=True)
    grid = Grid(json.loads(args.pads.read_text()))
    graphs = {net: net_graph(grid, net) for net in sorted(grid.terminals)}
    t0 = time.time()
    if args.resume:
        routed = load_routes(json.loads(args.resume.read_text()), grid)
        order = json.loads(args.resume.read_text())["stats"]["maze"]["order"]
        if shared_cells(routed) or set(routed) != set(grid.terminals):
            raise SystemExit(f"{args.resume} does not match the pads")
    else:
        routed, order = warm_start(grid, graphs, args.tries, args.seed, say)
        routed = resolve(grid, graphs, routed, args.workers, args.seed, say)
    maze = score(routed)
    say(f"{'resumed' if args.resume else 'maze'} routing: {maze[0]} vias, {maze[1]} crossings, {maze[2]} steps (objective {cost(routed)})")
    routed = improve(grid, graphs, routed, args.seconds, args.workers, args.seed, say)
    vias, cross, steps = score(routed)
    routes = emit(routed, grid)
    routes["grid"] = {"col0": COL0, "row0": ROW0, "pitch": PITCH}
    routes["rules"] = {"track": TRACK, "via": VIA, "via_drill": VIA_DRILL, "clearance": CLEARANCE}
    routes["weights"] = {"via": W_VIA, "crossing": W_CROSS, "step": W_STEP}
    routes["stats"] = {"vias": vias, "crossings": cross, "steps": steps, "objective": cost(routed),
                       "nets": len(routed), "seconds": round(time.time() - t0),
                       "maze": {"vias": maze[0], "crossings": maze[1], "steps": maze[2], "order": order}}
    args.out.write_text(json.dumps(routes, indent=1) + "\n")
    say(f"wrote {args.out}: {len(routed)} nets, {vias} vias, {cross} crossings, {steps} steps "
        f"(objective {cost(routed)}); {len(routes['tracks'])} tracks, {round(time.time() - t0)} s")


if __name__ == "__main__":
    main()
