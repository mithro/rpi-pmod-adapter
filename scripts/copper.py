"""The copper's sizes and shapes, shared by the router (route_pcb.py),
the board generator (make_pcb.py) and the checker (check_pcb.py): a
track's width by its net, the via, and the 45-degree corners every right
angle of a routed path is drawn with.

A net is one width from end to end: the signals 0.25 mm, the power nets
(GND, the Pi's 3V3 and each plug's VCC) 0.6 mm, with no neck anywhere.
A 0.6 mm track needs 1.35 mm from a 1.7 mm pad's centre (0.85 of pad,
the 0.2 mm clearance, 0.3 of track), more than the 1.27 mm routing
grid's pitch: a power track does not pass between two pins 2.54 mm
apart, nor run in the row or column beside a row of pins, and it
reaches a pin end on.  The router keeps a power net out of every cell
where its width does not fit and gives it two lines of its own
(route_pcb.py: a lane along the plug edge, and a column past the
socket's pin-1 end), and the board generator and the checker both
refuse a segment that is not clear at its net's width (segment_clear).  The via is 0.8 mm on a
0.4 mm drill, the common size; two in neighbouring cells clear each
other by 0.47 mm.  No copper enters a mounting hole's land, where the
standoff sits (pad_box).  No via stands under the silk's lettering:
silk_clear() keeps one SILK_VIA from every label, rail box and reference.
"""

from __future__ import annotations

import math

TRACK = 0.25
POWER_TRACK = 0.6
VIA, VIA_DRILL = 0.8, 0.4
POWER_NETS = ("GND", "+3V3", "VCC_IN", "VCC_OUT", "VCC_BIDIR")
#: The rules, mm: the copper clearance, the clearance to the board's
#: edge, and a margin on top of every clearance so that a rounded
#: coordinate still passes DRC.
CLEARANCE, EDGE_CLEARANCE, MARGIN = 0.2, 0.5, 0.015
#: A via's copper stays this far from the silk's ink on either side: a
#: tented via still leaves a dimple that breaks a letter printed over it.
SILK_VIA = 0.1
#: A corner is cut this far along each leg: half a grid step, so a
#: staircase of single steps becomes one straight diagonal.  Where two
#: corners turn the same way one step apart (a hairpin) the cuts are
#: shorter, leaving a straight piece between two 45-degree bends rather
#: than a right angle between two diagonals.  Where the diagonal would
#: come within the clearance of another net's pad (the corner of a
#: square pad diagonally across from the corner's cell) the cut is
#: shortened to the first of CUTS that clears it at the net's width, or
#: left out.  A corner
#: that turns by less than TURN_MIN degrees (a track's last step onto a
#: pad a little off the grid) is left as it is.
CHAMFER, HAIRPIN_CHAMFER, TURN_MIN = 0.635, 0.4, 20.0
CUTS = (CHAMFER, 0.45, 0.3)
#: A staircase's step this much longer than two cuts still runs into one diagonal.
STUB_MAX = 0.25
#: A track's last step onto a via is cut whole when it is no longer than
#: this: the diagonal runs into the via itself (see chamfer's free ends).
END_STEP_MAX = 2 * CHAMFER + STUB_MAX


def is_power(net: str) -> bool:
    return net.lstrip("/") in POWER_NETS


def width_of(net: str) -> float:
    """A net's nominal width, as routes.json records it."""
    return POWER_TRACK if is_power(net) else TRACK


def pad_box(pad: dict) -> tuple[float, float, float, float, str, str, tuple[str, ...]]:
    """A pad as an obstacle: its bounding box (x0, y0, x1, y1), net,
    shape, "circle" for a round pad (an oval one as wide as high) and
    "rect" for any other, and the copper layers it is on ("F", "B"),
    tab frame, from a pads.json entry: x, y, sx, sy, rot, net, shape,
    layers.  A mounting hole's entry has "land", the diameter of the
    standoff's land round it: the land is the obstacle, a round one of
    no net on both layers and shape "land", so copper stays out of where
    the standoff and the screw's head sit."""
    if pad.get("land"):
        half = pad["land"] / 2
        return (pad["x"] - half, pad["y"] - half, pad["x"] + half, pad["y"] + half, "", "land", ("F", "B"))
    hx, hy = (pad["sy"] / 2, pad["sx"] / 2) if abs(pad["rot"] % 180 - 90) < 1e-6 else (pad["sx"] / 2, pad["sy"] / 2)
    return (pad["x"] - hx, pad["y"] - hy, pad["x"] + hx, pad["y"] + hy, pad["net"], pad.get("shape", "rect"),
            tuple(pad.get("layers", ("F", "B"))))


def on_layer(box, layer: str | None) -> bool:
    """Whether a pad box is on a copper layer (any, for None)."""
    return layer is None or len(box) < 7 or layer in box[6]


def segments_cross(a, b, c, d) -> bool:
    """Whether segments ab and cd meet (touching counts)."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    def between(p, q, r):
        return (min(p[0], q[0]) - 1e-9 <= r[0] <= max(p[0], q[0]) + 1e-9
                and min(p[1], q[1]) - 1e-9 <= r[1] <= max(p[1], q[1]) + 1e-9)
    s1, s2, s3, s4 = side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b)
    if (s1 > 0) != (s2 > 0) and (s3 > 0) != (s4 > 0) and s1 * s2 < 0 and s3 * s4 < 0:
        return True
    return ((abs(s1) < 1e-9 and between(a, b, c)) or (abs(s2) < 1e-9 and between(a, b, d))
            or (abs(s3) < 1e-9 and between(c, d, a)) or (abs(s4) < 1e-9 and between(c, d, b)))


def point_box_distance(p, box) -> float:
    dx = max(box[0] - p[0], 0.0, p[0] - box[2])
    dy = max(box[1] - p[1], 0.0, p[1] - box[3])
    return math.hypot(dx, dy)


def point_segment_distance(p, a, b) -> float:
    ax, ay = a
    vx, vy = b[0] - ax, b[1] - ay
    length2 = vx * vx + vy * vy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * vx + (p[1] - ay) * vy) / length2))
    return math.hypot(p[0] - (ax + t * vx), p[1] - (ay + t * vy))


def segment_box_distance(a, b, box) -> float:
    """How far a segment is from a pad: for a round one, from its centre
    less its radius (negative inside it); for a box, both being convex,
    the nearest points are at a corner of one of them, and a segment
    that enters or crosses the box is at distance 0."""
    if box[5] in ("circle", "land"):
        centre = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        return point_segment_distance(centre, a, b) - (box[2] - box[0]) / 2
    corners = ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))
    if any(segments_cross(a, b, c, d) for c, d in zip(corners, corners[1:] + corners[:1])):
        return 0.0
    return min(point_box_distance(a, box), point_box_distance(b, box),
               *(point_segment_distance(c, a, b) for c in corners))


def segment_clear(net: str, a, b, w: float, boxes, edge, layer: str | None = None) -> bool:
    """Whether a segment of a net drawn w wide on a copper layer ("F" or
    "B"; None for either) clears every other net's pad on that layer by
    CLEARANCE and the edge by EDGE_CLEARANCE (edge is a function of a
    point giving its distance inside the outline), MARGIN on top of both.
    A mounting hole's land (shape "land") is no copper, only a place
    copper stays out of: the segment's own edge must be outside it."""
    if min(edge(a), edge(b)) < EDGE_CLEARANCE + w / 2 + MARGIN - 1e-9:
        return False
    return all(box[4] == net or not on_layer(box, layer)
               or segment_box_distance(a, b, box) >= (0 if box[5] == "land" else CLEARANCE) + w / 2 + MARGIN - 1e-9
               for box in boxes)


def silk_distance(p, item) -> float:
    """How far a point is from a piece of silk, a pads.json "silk" entry:
    {"side", "kind": "rect", "x0", "y0", "x1", "y1"} for a filled box (a
    label's ink, a knockout block) or {"side", "kind": "line", "x0",
    "y0", "x1", "y1", "width"} for a stroke; 0 inside it."""
    if item["kind"] == "rect":
        return point_box_distance(p, (item["x0"], item["y0"], item["x1"], item["y1"]))
    return max(0.0, point_segment_distance(p, (item["x0"], item["y0"]), (item["x1"], item["y1"])) - item["width"] / 2)


def silk_clear(p, silk) -> bool:
    """Whether a via at p clears every piece of silk, on either side of
    the board, by SILK_VIA and the margin."""
    return all(silk_distance(p, item) >= VIA / 2 + SILK_VIA + MARGIN - 1e-9 for item in silk)


def edge_distance(x: float, y: float, outline) -> float:
    """How far inside the board's outline a point is: the rectangle's
    sides, or the corner arc where the point is in a corner's square.
    The outline is the corners' (cx, cy, radius), the centre of each arc."""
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


def via_ends(points: list, vias, boxes=(), net: str | None = None) -> tuple[bool, bool]:
    """Which ends of a track a diagonal may run straight into: those on
    a via (routes.json's vias) and those on the centre of a through-hole
    pad of the track's own net (boxes, as pad_box gives them: a pad on
    both layers)."""
    at = {(round(v["x"], 3), round(v["y"], 3)) for v in vias}
    at |= {(round((b[0] + b[2]) / 2, 3), round((b[1] + b[3]) / 2, 3)) for b in boxes
           if net and b[4] == net and len(b[6]) == 2}
    return tuple((round(p[0], 3), round(p[1], 3)) in at for p in (points[0], points[-1]))


def joints(tracks) -> dict[str, set]:
    """Net -> where its tracks end (routes.json's tracks): a point of
    another track there is a junction."""
    out: dict[str, set] = {}
    for t in tracks:
        for p in (t["points"][0], t["points"][-1]):
            out.setdefault(t["net"], set()).add((round(p[0], 3), round(p[1], 3)))
    return out


def pieces(points: list, vias, boxes=(), net: str | None = None, ends=()) -> list[list]:
    """A track's polyline cut at every via it passes through on the way,
    at every pad of its own net (boxes, as pad_box gives them) and
    wherever another track of the net ends on it (ends, from joints()):
    a corner standing there is where tracks meet, not a corner to cut,
    or the cut would carry the copper round the point they meet at."""
    at = {(round(v["x"], 3), round(v["y"], 3)) for v in vias} | set(ends)
    at |= {(round((b[0] + b[2]) / 2, 3), round((b[1] + b[3]) / 2, 3)) for b in boxes if net and b[4] == net}
    out, piece = [], [points[0]]
    for p in points[1:-1]:
        piece.append(p)
        if (round(p[0], 3), round(p[1], 3)) in at:
            out.append(piece)
            piece = [p]
    out.append(piece + [points[-1]])
    return out


def chamfer(points: list, clear=None, free: tuple[bool, bool] = (False, False)) -> list[tuple[float, float]]:
    """A polyline with every corner cut off: the path leaves each leg a
    little before the corner and joins the next a little after it, by
    the longest of CUTS whose diagonal clear(a, b) accepts (every one,
    without clear).  Collinear pieces are merged and zero-length ones
    dropped.

    An end that is free (the track's first point, its last) stands on a
    via or a through-hole pin, which a track may enter at 45 degrees.  Cut the usual way, a
    track whose last step turns onto the via would end in a diagonal and
    then half a step straight into the via, a kink beside the ring.
    There the last corner is cut by the whole step, so the diagonal runs
    into the via's centre; along a staircase every second corner is cut
    whole and the ones between not at all, which is the same diagonal
    half a step along.  Where that diagonal is not clear the end is cut
    the usual way."""
    pts = [tuple(p) for p in points]
    if len(pts) < 3:
        return pts
    for ends in ((True, True), (False, True), (True, False)):
        if all(f or not e for e, f in zip(ends, free)) and any(ends):
            out = _chamfer(pts, clear, ends)
            if out is not None:
                return out
    return _chamfer(pts, clear, (False, False))


def _whole_cuts(lengths: list, turns: list, from_end: bool) -> dict[int, float] | None:
    """Corner -> cut, for the corners that running a diagonal into the
    track's end changes: the whole step, none, the whole step, ... back
    along the staircase from that end.  None where the end's last step
    does not turn onto it or the legs do not fit."""
    n = len(turns)
    leg = (lambda k: n - k) if from_end else (lambda k: k)             # the k-th leg from the end
    corner = (lambda k: n - 1 - k) if from_end else (lambda k: k)      # the corner after it
    cuts: dict[int, float] = {}
    k = 0
    while True:
        if k >= n or not turns[corner(k)]:
            return cuts or None
        d = lengths[leg(k)]
        if d > END_STEP_MAX or lengths[leg(k + 1)] < d - 1e-6:
            return cuts or None
        cuts[corner(k)] = d
        left = lengths[leg(k + 1)] - d
        if left > 1e-6:
            # The next leg runs on: its far corner is cut the usual way
            # from what is left of it, or the leg is too short for that.
            if k + 1 < n and turns[corner(k + 1)]:
                if left < CHAMFER - 1e-6:
                    return None
                # Negative: at most, not exactly.  The stub's length more
                # than the usual cut is allowed, so that a step a little
                # longer than the grid's still runs into one diagonal
                # (_chamfer's stub rule) next to an end cut whole.
                cuts[corner(k + 1)] = -min(CHAMFER + STUB_MAX, left / 2)
            return cuts
        if k + 1 >= n:
            return cuts
        if turns[corner(k + 1)] != -turns[corner(k)]:
            return None                    # not a staircase: the leg is all cut away at a hairpin
        cuts[corner(k + 1)] = 0.0
        k += 2
        if k >= n or turns[corner(k)] != -turns[corner(k - 1)] or lengths[leg(k)] > END_STEP_MAX:
            return cuts                    # the staircase ends: the usual cut from here


def _chamfer(pts: list, clear, ends: tuple[bool, bool]) -> list[tuple[float, float]] | None:
    """chamfer() with a diagonal run into each of the ends asked for;
    None where one of them cannot be."""
    legs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    lengths = [math.hypot(*v) for v in legs]
    turns = []     # at each interior point: +1/-1 for a turn, 0 for straight on
    for u, v in zip(legs, legs[1:]):
        cross = u[0] * v[1] - u[1] * v[0]
        dot = u[0] * v[0] + u[1] * v[1]
        angle = math.degrees(math.atan2(abs(cross), dot))
        turns.append(0 if angle < TURN_MIN else (1 if cross > 0 else -1))
    # The most each leg may be cut at either end: half of it, or less on
    # a hairpin's middle leg.
    room = []
    for i, length in enumerate(lengths):
        before = turns[i - 1] if i > 0 else 0
        after = turns[i] if i < len(turns) else 0
        hairpin = before and after and before == after and length < 2 * CHAMFER + 1e-6
        room.append(min(HAIRPIN_CHAMFER if hairpin else CHAMFER, length / 2))
    most_at = [min(room[i], room[i + 1]) for i in range(len(turns))]
    # A staircase's step a little longer than the grid's (a power net
    # stepping off its own line): two full cuts would leave a stub of
    # the step between two parallel diagonals, so one of them, the one
    # whose other leg has the room, is cut by the stub more and the
    # two run into one.
    for j in range(1, len(lengths) - 1):
        stub = lengths[j] - 2 * CHAMFER
        if not (1e-6 < stub < STUB_MAX and turns[j - 1] and turns[j] == -turns[j - 1]):
            continue
        for corner, other, far in ((j - 1, j - 1, j - 2), (j, j + 1, j + 1)):
            taken = CHAMFER if 0 <= far < len(turns) and turns[far] else 0.0
            if lengths[other] - taken >= CHAMFER + stub - 1e-6:
                most_at[corner] = CHAMFER + stub
                break
    whole: dict[int, float] = {}
    for from_end, wanted in ((False, ends[0]), (True, ends[1])):
        if not wanted:
            continue
        cuts = _whole_cuts(lengths, turns, from_end)
        if cuts is None or any(i in whole for i in cuts):
            return None
        whole.update(cuts)
    for i, d in whole.items():
        if d < 0:
            most_at[i] = min(most_at[i], -d)
    whole = {i: d for i, d in whole.items() if d >= 0}
    out = [pts[0]]
    for i, turn in enumerate(turns):
        corner = pts[i + 1]
        if not turn or whole.get(i) == 0.0:
            out.append(corner)
            continue
        u, v = legs[i], legs[i + 1]
        if i in whole:
            d = whole[i]
            a = (corner[0] - u[0] / lengths[i] * d, corner[1] - u[1] / lengths[i] * d)
            b = (corner[0] + v[0] / lengths[i + 1] * d, corner[1] + v[1] / lengths[i + 1] * d)
            if clear is not None and not clear(a, b):
                return None
            out.extend((a, b))
            continue
        most = most_at[i]
        for d in (most, *(c for c in CUTS if c < most)):
            a = (corner[0] - u[0] / lengths[i] * d, corner[1] - u[1] / lengths[i] * d)
            b = (corner[0] + v[0] / lengths[i + 1] * d, corner[1] + v[1] / lengths[i + 1] * d)
            if clear is None or clear(a, b):
                out.extend((a, b))
                break
        else:
            out.append(corner)
    out.append(pts[-1])
    # Drop repeats and merge straight-on pieces.
    clean: list[tuple[float, float]] = []
    for p in out:
        if clean and math.dist(clean[-1], p) < 1e-6:
            continue
        if len(clean) >= 2:
            a, b = clean[-2], clean[-1]
            cross = (b[0] - a[0]) * (p[1] - b[1]) - (b[1] - a[1]) * (p[0] - b[0])
            dot = (b[0] - a[0]) * (p[0] - b[0]) + (b[1] - a[1]) * (p[1] - b[1])
            if abs(cross) < 1e-6 and dot > 0:
                clean[-1] = p
                continue
        clean.append(p)
    return clean


if __name__ == "__main__":
    # A 1.7 mm pad at the origin on another net: a power segment through
    # the neighbouring cell is too near, as is one at the edge.
    pad = (-0.85, -0.85, 0.85, 0.85, "/UI_IN0", "rect", ("F", "B"))
    back = pad[:6] + (("B",),)
    far = lambda p: 10.0  # noqa: E731
    print("beside a pad", segment_clear("GND", (1.27, -5), (1.27, 5), POWER_TRACK, [pad], far),
          "half a cell off", segment_clear("GND", (0.635, -5), (0.635, 5), POWER_TRACK, [pad], far),
          "own pad", segment_clear("GND", (0, -5), (0, 5), POWER_TRACK, [pad[:4] + ("GND", "rect")], far),
          "at the edge", segment_clear("GND", (0, 0), (5, 0), POWER_TRACK, [], lambda p: 0.7),
          "on F over a back pad", segment_clear("GND", (0, -5), (0, 5), POWER_TRACK, [back], far, "F"),
          "on B over it", segment_clear("GND", (0, -5), (0, 5), POWER_TRACK, [back], far, "B"))
    label = {"side": "F", "kind": "rect", "x0": 0, "y0": 0, "x1": 2, "y1": 1}
    line = {"side": "B", "kind": "line", "x0": 0, "y0": 0, "x1": 5, "y1": 0, "width": 0.12}
    print("via under a label", silk_clear((1, 0.5), [label]), "beside it", silk_clear((2.6, 0.5), [label]),
          "on a silk line", silk_clear((2, 0.3), [line]), "off it", silk_clear((2, 0.6), [line]))
    print("through a pad", segment_box_distance((-5, 0), (5, 0), pad),
          "into a pad", segment_box_distance((-5, 0), (0, 0), pad),
          "past a pad", round(segment_box_distance((-5, 1), (5, 1), pad), 3))
    # A corner diagonally across from that pad: the full cut passes its
    # corner by 0.02, so the cut shortens; across from a round pad it stays.
    corner = [(1.27, -5), (1.27, 1.27), (-5, 1.27)]
    square = lambda a, b: segment_clear("GND", a, b, TRACK, [pad], far)  # noqa: E731
    round_ = lambda a, b: segment_clear("GND", a, b, TRACK, [pad[:5] + ("circle",)], far)  # noqa: E731
    on_f = lambda a, b: segment_clear("GND", a, b, TRACK, [back], far, "F")  # noqa: E731
    print("across a square pad", [(round(x, 3), round(y, 3)) for x, y in chamfer(corner, square)])
    print("across a round pad", [(round(x, 3), round(y, 3)) for x, y in chamfer(corner, round_)])
    print("over a back pad, on F", [(round(x, 3), round(y, 3)) for x, y in chamfer(corner, on_f)])
    for name, path in (("corner", [(0, 0), (2.54, 0), (2.54, 2.54)]),
                       ("staircase", [(0, 0), (1.27, 0), (1.27, 1.27), (2.54, 1.27), (2.54, 2.54), (3.81, 2.54)]),
                       ("hairpin", [(0, 0), (2.54, 0), (2.54, 1.27), (0, 1.27)]),
                       ("onto a pad", [(0, 0), (0, 2.54), (0.1, 3.81)])):
        print(name, [(round(x, 3), round(y, 3)) for x, y in chamfer(path)])
    # Onto a via: the last corner cut whole, the staircase half a step along.
    for name, path in (("corner onto a via", [(0, 0), (2.54, 0), (2.54, 1.27)]),
                       ("staircase onto a via", [(0, 0), (1.27, 0), (1.27, 1.27), (2.54, 1.27), (2.54, 2.54), (3.81, 2.54)]),
                       ("between two vias", [(0, 0), (1.27, 0), (1.27, 1.27), (2.54, 1.27)]),
                       ("straight onto a via", [(0, 0), (1.27, 0), (1.27, 3.81)]),
                       ("hairpin onto a via", [(0, 0), (2.54, 0), (2.54, 1.27), (1.27, 1.27)])):
        both = name.startswith("between")
        print(name, [(round(x, 3), round(y, 3)) for x, y in chamfer(path, None, (both, True))])
