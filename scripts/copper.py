"""The copper's sizes and shapes, shared by the router (route_pcb.py),
the board generator (make_pcb.py) and the checker (check_pcb.py): a
track's width by its net, the via, and the 45-degree corners every right
angle of a routed path is drawn with.

The power nets (GND, the Pi's 3V3 and each plug's VCC) run wide, so
they are told apart at a glance: 0.6 mm in the open, necked to 0.38 mm
where a segment would otherwise come within the clearance of another
net's pad or the board's edge (on the 1.27 mm routing grid a cell beside
a 1.7 mm header pad leaves 0.42 mm, so 0.38 mm is the most that passes
there with the 0.2 mm clearance and the margin), and to the signals'
0.25 mm in the last resort.  Each segment's width is decided by segment_width() from
the pads around it, by the board generator and the checker alike.  The
via is 0.8 mm on a 0.4 mm drill, the common size; two in neighbouring
cells clear each other by 0.47 mm.
"""

from __future__ import annotations

import math

TRACK = 0.25
POWER_TRACK, NECK_TRACK = 0.6, 0.38
POWER_WIDTHS = (POWER_TRACK, NECK_TRACK, TRACK)   # the first that fits
VIA, VIA_DRILL = 0.8, 0.4
POWER_NETS = ("GND", "+3V3", "VCC_IN", "VCC_OUT", "VCC_BIDIR")
#: The rules, mm: the copper clearance, the clearance to the board's
#: edge, and a margin on top of every clearance so that a rounded
#: coordinate still passes DRC.
CLEARANCE, EDGE_CLEARANCE, MARGIN = 0.2, 0.5, 0.025
#: A corner is cut this far along each leg: half a grid step, so a
#: staircase of single steps becomes one straight diagonal.  Where two
#: corners turn the same way one step apart (a hairpin) the cuts are
#: shorter, leaving a straight piece between two 45-degree bends rather
#: than a right angle between two diagonals.  Where the diagonal would
#: come within the clearance of another net's pad (the corner of a
#: square pad diagonally across from the corner's cell) the cut is
#: shortened to the first of CUTS that clears it, or left out.  A corner
#: that turns by less than TURN_MIN degrees (a track's last step onto a
#: pad a little off the grid) is left as it is.
CHAMFER, HAIRPIN_CHAMFER, TURN_MIN = 0.635, 0.4, 20.0
CUTS = (CHAMFER, 0.45, 0.3)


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
    layers."""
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
    if box[5] == "circle":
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
    point giving its distance inside the outline), MARGIN on top of both."""
    if min(edge(a), edge(b)) < EDGE_CLEARANCE + w / 2 + MARGIN - 1e-9:
        return False
    return all(box[4] == net or not on_layer(box, layer)
               or segment_box_distance(a, b, box) >= CLEARANCE + w / 2 + MARGIN - 1e-9 for box in boxes)


def segment_width(net: str, a, b, boxes, edge, layer: str | None = None) -> float:
    """The width a segment of a net on a layer is drawn at: a signal's
    TRACK; for a power net the first of POWER_WIDTHS that is clear
    (segment_clear)."""
    if not is_power(net):
        return TRACK
    for w in POWER_WIDTHS:
        if segment_clear(net, a, b, w, boxes, edge, layer):
            return w
    return TRACK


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


def chamfer(points: list, clear=None) -> list[tuple[float, float]]:
    """A polyline with every corner cut off: the path leaves each leg a
    little before the corner and joins the next a little after it, by
    the longest of CUTS whose diagonal clear(a, b) accepts (every one,
    without clear).  Collinear pieces are merged and zero-length ones
    dropped."""
    pts = [tuple(p) for p in points]
    if len(pts) < 3:
        return pts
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
    out = [pts[0]]
    for i, turn in enumerate(turns):
        corner = pts[i + 1]
        if not turn:
            out.append(corner)
            continue
        u, v = legs[i], legs[i + 1]
        most = min(room[i], room[i + 1])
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
    # A 1.7 mm pad at the origin on another net: a segment through the
    # neighbouring cell necks to 0.4, one two cells away runs at 0.6.
    pad = (-0.85, -0.85, 0.85, 0.85, "/UI_IN0", "rect", ("F", "B"))
    back = pad[:6] + (("B",),)
    far = lambda p: 10.0  # noqa: E731
    print("beside a pad", segment_width("GND", (1.27, -5), (1.27, 5), [pad], far),
          "two cells off", segment_width("GND", (2.54, -5), (2.54, 5), [pad], far),
          "own pad", segment_width("GND", (1.27, -5), (1.27, 5), [pad[:4] + ("GND", "rect")], far),
          "at the edge", segment_width("GND", (0, 0), (5, 0), [], lambda p: 0.7),
          "a signal", segment_width("/UI_IN0", (1.27, -5), (1.27, 5), [pad], far),
          "on F beside a back pad", segment_width("GND", (1.27, -5), (1.27, 5), [back], far, "F"),
          "on B beside it", segment_width("GND", (1.27, -5), (1.27, 5), [back], far, "B"))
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
