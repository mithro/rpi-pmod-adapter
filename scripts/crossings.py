#!/usr/bin/env python3
"""Count, minimise and draw the trace crossings between the Pi's header and
the Pmod plugs, for the pin map as built and for other allocations of the
GPIOs.  Writes docs/crossings.md and the diagrams in docs/crossings/.

The model is abstract: it knows where the pins are, not the board's copper.
Every signal is three straight lines, a vertical one from its header pin, a
horizontal track, and a vertical one to its plug pin.  The pins stand where
the board has them (labels.py), in two rows a header; the rows facing the
channel between header and plugs are the near rows (the header's even pins,
a plug's pins 7 to 12), the others the far rows.  A line from a near-row pin
leaves in the pin's own column.  A line from a far-row pin has to pass
between two pins of the near row, through the gap left or right of its
column, and a gap takes one line at most.

Two signals cross when their order left to right at the header is not their
order at the plugs, and with the tracks well ordered they cross exactly
once then and never otherwise.  So the crossings of a pin map are the pairs
out of order, minimised over the gaps the far-row pins use.  A crossing of
two signals of one plug is a self-crossing: those depend on which GPIO
carries which bit of the plug, and are what is minimised first.  The
crossings between plugs depend only on which GPIOs a plug has.

What a pin map must keep (RULES in docs/crossings.md says the same):

  * a plug carries one Tiny Tapeout bank, bit n on the Pmod pin of bit n
    (pinmap.PMOD_PIN), and the plugs stay where they are;
  * GPIO 0 and 1 are the ID EEPROM's;
  * a hardware UART's TX drives ui_in[3] and its RX reads uo_out[4], and
    the same for ui_in[7] and uo_out[0]; the two UARTs may trade places,
    a UART's own two pins stay together (UARTS);
  * the SPI slave's four pins stay on uio[0] to uio[3] (SPI_SLAVE).

A case (CASES) adds to that: whether the Pi 5's PIO roles are kept, for
every bank (pio: every GPIO stays in its plug) or for the Bidir bank alone
(pio_bidir: its GPIOs stay, the chip selects on GPIO 6 and 7 and the QSPI
data on 12 and 13; the In and Out banks may trade GPIOs, the In bank's
PIO OUT window growing to hold them); whether GPIO 2 and 3, which have
the Pi's pull-ups on them, may carry signals; and what is minimised
(all_first: every crossing alike, which is what decides whether the board
can be routed when a plug is far from its GPIOs; else the self-crossings
first).

The same numbers are reached three ways, and every run compares them:

  * count() tries every choice of gaps and counts the pairs out of order,
    with no solver;
  * optimise() is a CP-SAT model of the whole question, the allocation
    and the gaps together, that proves the least self-crossings a case
    allows (then the least crossings in all; the fewest GPIOs changing
    plug and the fewest bits moved only settle ties);
  * draw() lays the tracks out with a second CP-SAT model, then counts the
    places where a horizontal line of one signal meets a vertical line of
    another in the finished drawing.

The pin map each case settled on is written down in CASES, since the solver
may return any of several equally good ones.

Run: scripts/kicad10.sh crossings            write the page and the diagrams
     scripts/kicad10.sh crossings --check    fail if they are not what this
                                             script writes now, or a case's
                                             pin map breaks its rules
     scripts/kicad10.sh crossings --solve    minimise every case afresh (some
                                             minutes) and fail if a pin map
                                             in CASES is not as good
(or directly: uv run --no-project --with 'ortools==9.15.6755' python -I
scripts/crossings.py)
"""

from __future__ import annotations

import argparse
import itertools
import sys
from dataclasses import dataclass
from pathlib import Path

from ortools.sat.python import cp_model

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import labels  # noqa: E402
import pinmap  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs" / "crossings.md"
IMAGES = ROOT / "docs" / "crossings"

#: A pin map: for each plug in pinmap.PLUGS' order, the GPIO of bit 0 to 7.
Map = tuple[tuple[int, ...], ...]
AS_BUILT: Map = tuple(p.gpio for p in pinmap.PLUGS)
#: Where the map as built has each GPIO: (plug, bit).
BUILT_AT = {g: (i, k) for i, row in enumerate(AS_BUILT) for k, g in enumerate(row)}

#: The hardware UARTs, (TX, RX): UART0, and UART3 on the Pi 4 or UART2 on the Pi 5.
UARTS = ((14, 15), (4, 5))
#: The SPI slave (BSC on the Pi 4, SPI4 on the Pi 5): CS, MOSI, MISO, SCLK.
SPI_SLAVE = (8, 10, 9, 11)
#: The Pi 5 PIO roles that name one pin: the chip selects (JMP PIN) ...
PIO_CHIP_SELECTS = (6, 7)
#: ... and the QSPI data window's two pins outside the SPI slave, which may trade bits.
PIO_QSPI_DATA = (12, 13)
#: The GPIOs with the Pi's own 1.8k pull-ups, left open unless a case allows them.
PULLED_UP = pinmap.OPEN
HELD = {g for pair in UARTS for g in pair} | set(SPI_SLAVE)


@dataclass(frozen=True)
class Case:
    key: str                 # the diagram's file name
    title: str
    note: str                # a paragraph for the page
    pio: bool = False        # the Pi 5 PIO roles are kept
    pio_bidir: bool = False  # only the Bidir plug's: its GPIOs stay, QSPI data and chip selects in place
    pulled_up: bool = False  # GPIO 2 and 3 may carry signals
    gpio: Map = AS_BUILT     # the pin map the case settled on
    optimised: bool = True   # --solve proves no pin map under the case's rules does better
    all_first: bool = False  # what is minimised: every crossing alike (self-crossings break ties), not self-crossings first


CASES = (
    Case("current", "the pin map as built",
         "The board as it is. The plugs are in the order of the Tiny Tapeout demoboard's hosts, "
         "which the board meets half a turn round: Out, Bidir, In along the plug edge as drawn. "
         "The Bidir bank keeps the GPIOs of its Pi 5 PIO roles (QSPI data on GPIO 9, 10, 12, 13, "
         "chip selects on 8, 6, 7); the In and Out banks share the rest so that the fewest lines "
         "cross. The In bank's PIO OUT window is GPIO 14 to 27, with GPIO 4 its SET pin; the "
         "other GPIOs inside that window are the Out bank's, which the Pi only reads.",
         pio_bidir=True, all_first=True),
    Case("banks-kept", "every bank on the GPIOs it had before the plugs were reordered",
         "The In bank on GPIO 14 and 16 to 21, its PIO OUT window when the In plug was at the "
         "other end of the board. Four of those GPIOs are at the far end of the header from the "
         "In plug now, and six of the Out bank's are far from the Out plug: the lines cross three "
         "times as often, and the board could not be routed this way without a short.",
         pio_bidir=True, optimised=False,
         gpio=((5, 26, 24, 23, 15, 25, 22, 27), (8, 10, 9, 11, 13, 12, 6, 7), (21, 16, 18, 14, 20, 19, 17, 4))),
    Case("any-bank", "any GPIO on any bank",
         "The Bidir bank's PIO roles given up too: GPIO 13 and 7's bits go to GPIO 6 and 25, so "
         "the QSPI data is no longer on neighbouring GPIOs. Six crossings fewer than the board has.",
         all_first=True,
         gpio=((5, 26, 19, 13, 15, 21, 20, 16), (8, 10, 9, 11, 6, 12, 7, 25), (24, 23, 18, 14, 22, 27, 17, 4))),
)

# ---------------------------------------------------------------- the pins

HALF = 1270     # a gap is half a pitch off its pins' columns; all x in micrometres
#: The diagram and the model shift the plugs a quarter pitch, so that no
#: line down to a plug runs along a line down from the header.
SHIFT = 635
#: Which gap each of a plug's far-row signal pins 1 to 4 uses: they are
#: neighbours, so no two share a gap only if those going left are left of
#: those going right.
PLUG_SIDES = tuple((-1,) * k + (1,) * (4 - k) for k in range(5))


def um(mm: float) -> int:
    return round(mm * 1000)


def header_far(pin: int) -> bool:
    return pin % 2 == 1


def plug_far(pin: int) -> bool:
    return pin <= 6


def header_x(pin: int) -> int:
    return um(labels.socket_pin_at(pin)[0])


def plug_x(plug: int, pin: int) -> int:
    return um(labels.plug_pin_at(plug, pin)[0]) + SHIFT


def top_x(gpio: int, side: int) -> int:
    """Where the line of ``gpio`` enters the channel at the header."""
    pin = pinmap.HEADER_PIN[gpio]
    return header_x(pin) + (side * HALF if header_far(pin) else 0)


def bottom_x(plug: int, bit: int, sides: tuple[int, ...]) -> int:
    """Where the line of a plug's bit leaves the channel."""
    pin = pinmap.PMOD_PIN[bit]
    return plug_x(plug, pin) + (sides[pin - 1] * HALF if plug_far(pin) else 0)


# ------------------------------------------------------- the rules, checked

def stays(case: Case) -> list[int]:
    """The GPIOs the case holds on the plug they are built on."""
    bidir = next(i for i, p in enumerate(pinmap.PLUGS) if p.bank == "uio")
    return [g for g, (i, _) in BUILT_AT.items() if case.pio or (case.pio_bidir and i == bidir)]


def broken_rules(case: Case) -> list[str]:
    """What the case's pin map breaks, in words; nothing if it stands."""
    out = []
    at = {g: (i, k) for i, row in enumerate(case.gpio) for k, g in enumerate(row)}
    allowed = set(BUILT_AT) | (set(PULLED_UP) if case.pulled_up else set())
    if [len(row) for row in case.gpio] != [8] * len(pinmap.PLUGS) or len(at) != 8 * len(pinmap.PLUGS):
        out.append("not one GPIO for each bit of each plug")
    if not set(at) <= allowed:
        out.append(f"uses GPIO {sorted(set(at) - allowed)}")
    straight = all(at.get(g) == BUILT_AT[g] for pair in UARTS for g in pair)
    (a_tx, a_rx), (b_tx, b_rx) = UARTS
    traded = (at.get(a_tx), at.get(a_rx), at.get(b_tx), at.get(b_rx)) == \
             (BUILT_AT[b_tx], BUILT_AT[b_rx], BUILT_AT[a_tx], BUILT_AT[a_rx])
    if not (straight or traded):
        out.append("a hardware UART is not on a Tiny Tapeout UART's two signals")
    if any(at.get(g) != BUILT_AT[g] for g in SPI_SLAVE):
        out.append("the SPI slave is not on uio[0] to uio[3]")
    if case.pio or case.pio_bidir:
        if any(at.get(g, (None,))[0] != BUILT_AT[g][0] for g in stays(case)):
            out.append("a GPIO has left its plug, so its PIO window")
        if any(at.get(g) != BUILT_AT[g] for g in PIO_CHIP_SELECTS):
            out.append("a chip select is not on its PIO JMP pin")
        if {at.get(g) for g in PIO_QSPI_DATA} != {BUILT_AT[g] for g in PIO_QSPI_DATA}:
            out.append("the QSPI data is not in its PIO window")
    return out


# ------------------------------------------------- counting, with no solver

@dataclass(frozen=True)
class Layout:
    inside: tuple[int, ...]      # the self-crossings of each plug
    between: int                 # crossings of signals of two different plugs
    top: dict[int, int]          # GPIO -> x of its line at the header
    bottom: dict[int, int]       # GPIO -> x of its line at its plug

    @property
    def self_crossings(self) -> int:
        return sum(self.inside)

    @property
    def crossings(self) -> int:
        return self.self_crossings + self.between


def out_of_order(top: list[int], bottom: list[int]) -> int:
    return sum((top[a] - top[b]) * (bottom[a] - bottom[b]) < 0 for a, b in itertools.combinations(range(len(top)), 2))


def count(gmap: Map) -> Layout:
    """The fewest self-crossings of a pin map, then the fewest crossings,
    over every choice of gaps: each one tried."""
    plug_of = {g: i for i, row in enumerate(gmap) for g in row}
    gpios = sorted(plug_of)
    far = [g for g in gpios if header_far(pinmap.HEADER_PIN[g])]
    best, cache = None, {}
    for sides in itertools.product((-1, 1), repeat=len(far)):
        top = {g: top_x(g, 0) for g in gpios}
        top.update({g: top_x(g, s) for g, s in zip(far, sides)})
        if len({top[g] for g in far}) < len(far):
            continue                      # two lines in one gap
        between = sum((top[a] - top[b]) * (plug_of[a] - plug_of[b]) < 0
                      for a, b in itertools.combinations(gpios, 2) if plug_of[a] != plug_of[b])
        parts = []
        for i, row in enumerate(gmap):
            key = (i, tuple(top[g] for g in row))
            if key not in cache:
                cache[key] = min(((out_of_order([top[g] for g in row], [bottom_x(i, k, ps) for k in range(8)]), ps)
                                  for ps in PLUG_SIDES), key=lambda v: v[0])
            parts.append(cache[key])
        score = (sum(p[0] for p in parts), between)
        if best is None or score < best[0]:
            best = (score, top, parts, between)
    _, top, parts, between = best
    bottom = {g: bottom_x(i, k, parts[i][1]) for i, row in enumerate(gmap) for k, g in enumerate(row)}
    return Layout(tuple(p[0] for p in parts), between, top, bottom)


# ----------------------------------------------- minimising, with CP-SAT

def optimise(case: Case, seconds: float = 600.0, all_first: bool = False) -> tuple[Map, int, int]:
    """The pin map with the fewest self-crossings the case's rules allow,
    then the fewest crossings: (map, self-crossings, crossings), proved."""
    gpios = sorted(set(BUILT_AT) | (set(PULLED_UP) if case.pulled_up else set()))
    plugs = len(pinmap.PLUGS)
    slots = 8 * plugs                     # slot 8 * plug + bit; a slot past them: the GPIO is left open
    spare = len(gpios) - slots
    m = cp_model.CpModel()

    # Where each line stands at the header: a far-row pin picks its gap.
    right, top = {}, {}
    for g in gpios:
        if header_far(pinmap.HEADER_PIN[g]):
            right[g] = m.NewBoolVar(f"right{g}")
            top[g] = top_x(g, -1) + 2 * HALF * right[g]
        else:
            top[g] = top_x(g, 0)
    # Where each slot's line stands at its plug.
    slot_x = []
    for i in range(plugs):
        r = {q: m.NewBoolVar(f"right{i}_{q}") for q in (1, 2, 3, 4)}
        for q in (1, 2, 3):
            m.AddImplication(r[q], r[q + 1])          # PLUG_SIDES
        for k in range(8):
            q = pinmap.PMOD_PIN[k]
            x = m.NewIntVar(0, um(100), f"x{i}_{k}")
            m.Add(x == (plug_x(i, q) - HALF + 2 * HALF * r[q] if plug_far(q) else plug_x(i, q)))
            slot_x.append(x)

    slot, plug, bottom, used = {}, {}, {}, {}
    for g in gpios:
        slot[g] = m.NewIntVar(0, slots + spare - 1, f"slot{g}")
        plug[g] = m.NewIntVar(0, plugs + spare - 1, f"plug{g}")   # an open GPIO: a plug of its own
        m.AddElement(slot[g], [s // 8 for s in range(slots)] + [plugs + s for s in range(spare)], plug[g])
        bottom[g] = m.NewIntVar(0, um(100), f"bottom{g}")
        m.AddElement(slot[g], slot_x + list(range(spare)), bottom[g])
        used[g] = m.NewBoolVar(f"used{g}")
        m.Add(slot[g] < slots).OnlyEnforceIf(used[g])
        m.Add(slot[g] >= slots).OnlyEnforceIf(used[g].Not())
    m.AddAllDifferent(list(slot.values()))
    # One line a gap: of two far-row neighbours with lines, not both into the gap between them.
    for a, b in itertools.permutations(right, 2):
        if top_x(a, 1) == top_x(b, -1):
            m.AddBoolOr([right[a].Not(), right[b], used[a].Not(), used[b].Not()])

    built = {g: 8 * i + k for g, (i, k) in BUILT_AT.items()}
    for g in SPI_SLAVE:
        m.Add(slot[g] == built[g])
    traded = m.NewBoolVar("uarts traded")
    for a, b in zip(*UARTS):                          # the two TX pins, then the two RX pins
        m.Add(slot[a] == built[a]).OnlyEnforceIf(traded.Not())
        m.Add(slot[b] == built[b]).OnlyEnforceIf(traded.Not())
        m.Add(slot[a] == built[b]).OnlyEnforceIf(traded)
        m.Add(slot[b] == built[a]).OnlyEnforceIf(traded)
    if case.pio or case.pio_bidir:
        for g in stays(case):
            m.Add(plug[g] == BUILT_AT[g][0])
        for g in PIO_CHIP_SELECTS:
            m.Add(slot[g] == built[g])
        for g in PIO_QSPI_DATA:
            m.AddAllowedAssignments([slot[g]], [(built[h],) for h in PIO_QSPI_DATA])

    self_crossings, crossings = [], []
    for a, b in itertools.combinations(gpios, 2):
        top_lt, bottom_lt, same, cross, inside, counted = (m.NewBoolVar("") for _ in range(6))
        m.Add(top[a] < top[b]).OnlyEnforceIf(top_lt)
        # An open GPIO has no line: it may stand where another does.
        m.Add(top[a] > top[b]).OnlyEnforceIf(top_lt.Not(), used[a], used[b])
        m.Add(bottom[a] < bottom[b]).OnlyEnforceIf(bottom_lt)
        m.Add(bottom[a] > bottom[b]).OnlyEnforceIf(bottom_lt.Not())
        m.Add(plug[a] == plug[b]).OnlyEnforceIf(same)
        m.Add(plug[a] != plug[b]).OnlyEnforceIf(same.Not())
        m.Add(top_lt != bottom_lt).OnlyEnforceIf(cross)
        m.Add(top_lt == bottom_lt).OnlyEnforceIf(cross.Not())
        m.AddBoolAnd([cross, same]).OnlyEnforceIf(inside)
        m.AddBoolOr([cross.Not(), same.Not()]).OnlyEnforceIf(inside.Not())
        m.AddBoolAnd([cross, used[a], used[b]]).OnlyEnforceIf(counted)
        m.AddBoolOr([cross.Not(), used[a].Not(), used[b].Not()]).OnlyEnforceIf(counted.Not())
        self_crossings.append(inside)
        crossings.append(counted)
    changed_plug, moved = [], []
    for g in gpios:
        home_plug, home_slot = (BUILT_AT[g][0], built[g]) if g in built else (plugs + PULLED_UP.index(g), slots + PULLED_UP.index(g))
        cp, mv = m.NewBoolVar(""), m.NewBoolVar("")
        m.Add(plug[g] != home_plug).OnlyEnforceIf(cp)
        m.Add(plug[g] == home_plug).OnlyEnforceIf(cp.Not())
        m.Add(slot[g] != home_slot).OnlyEnforceIf(mv)
        m.Add(slot[g] == home_slot).OnlyEnforceIf(mv.Not())
        changed_plug.append(cp)
        moved.append(mv)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = 16
    least = []
    # all_first: every crossing counts alike, the self-crossings only breaking ties.
    goals = [sum(self_crossings), sum(crossings), sum(changed_plug), sum(moved)]
    if all_first:
        goals[:2] = goals[1::-1]
    for goal in goals:
        m.Minimize(goal)
        status = solver.Solve(m)
        if status != cp_model.OPTIMAL:
            raise SystemExit(f"{case.key}: not proved in {seconds:.0f} s ({solver.StatusName(status)})")
        least.append(round(solver.ObjectiveValue()))
        m.Add(goal == least[-1])
    at = {solver.Value(slot[g]): g for g in gpios}
    return tuple(tuple(at[8 * i + k] for k in range(8)) for i in range(plugs)), *sorted(least[:2])


# ------------------------------------------------------------- the drawing

Seg = tuple[str, float, float, float]   # ("H", y, x1, x2) or ("V", x, y1, y2); x in mm, y in pixels

PLUG_COLOUR = ("#1f77b4", "#2a9d3a", "#d1602a")
RAIL_COLOUR = {"GND": "#111", "3V3": "#d4a000", "5V": "#c0392b", "VCC": "#8e3fbf"}
SCALE, MARGIN = 22, 110                 # pixels a millimetre; pixels left of x' 0
FAR_Y, NEAR_Y = 150, 206                # the header's rows
TRACK_Y, TRACK_PITCH = 262, 15


def track_order(layout: Layout, gpios: list[int]) -> list[int]:
    """Each signal's track, counted down from the header, with as few
    crossings as the order of the tracks can give: a line down from the
    header crosses the tracks above its own that pass under it, a line down
    to a plug those below its own."""
    n = len(gpios)
    top = [layout.top[g] for g in gpios]
    bottom = [layout.bottom[g] for g in gpios]
    spans = [(min(t, b), max(t, b)) for t, b in zip(top, bottom)]
    m = cp_model.CpModel()
    y = [m.NewIntVar(0, n - 1, f"y{g}") for g in gpios]
    m.AddAllDifferent(y)
    above = {}
    for i, j in itertools.combinations(range(n), 2):
        b = m.NewBoolVar("")
        m.Add(y[i] < y[j]).OnlyEnforceIf(b)
        m.Add(y[i] > y[j]).OnlyEnforceIf(b.Not())
        above[i, j], above[j, i] = b, b.Not()
    under = lambda x, i: spans[i][0] < x < spans[i][1]
    m.Minimize(sum(above[i, j] for i in range(n) for j in range(n) if i != j and under(top[j], i))
               + sum(above[j, i] for i in range(n) for j in range(n) if i != j and under(bottom[j], i)))
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1                 # the same drawing every run
    solver.parameters.random_seed = 0
    if solver.Solve(m) != cp_model.OPTIMAL or round(solver.ObjectiveValue()) != layout.crossings:
        raise SystemExit(f"the tracks' order gives {solver.ObjectiveValue():.0f} crossings, the count is {layout.crossings}")
    return [solver.Value(v) for v in y]


def meetings(segs: dict[str, list[Seg]]) -> list[tuple[float, float, str, str]]:
    """Every place a horizontal line of one net meets a vertical line of another: (x, y, net, net)."""
    out = []
    for a, b in itertools.permutations(segs, 2):
        for h in (s for s in segs[a] if s[0] == "H"):
            for v in (s for s in segs[b] if s[0] == "V"):
                if min(h[2], h[3]) < v[1] < max(h[2], h[3]) and min(v[2], v[3]) < h[1] < max(v[2], v[3]):
                    out.append((v[1], h[1], a, b))
    return out


def overlap(segs: dict[str, list[Seg]]) -> bool:
    """Two nets drawn along one line."""
    for a, b in itertools.combinations(segs, 2):
        for p in segs[a]:
            for q in segs[b]:
                if p[0] == q[0] and abs(p[1] - q[1]) < 1e-6 and \
                        max(min(p[2], p[3]), min(q[2], q[3])) < min(max(p[2], p[3]), max(q[2], q[3])) - 1e-6:
                    return True
    return False


def draw(case: Case, layout: Layout) -> str:
    """The case's diagram, as SVG."""
    mm = lambda x: x / 1000
    hx = lambda pin: mm(header_x(pin))
    px = lambda i, pin: mm(plug_x(i, pin))
    at = {g: (i, k) for i, row in enumerate(case.gpio) for k, g in enumerate(row)}
    gpios = sorted(at, key=lambda g: at[g])
    order = track_order(layout, gpios)
    plug_near = TRACK_Y + len(gpios) * TRACK_PITCH + 50
    plug_far_y = plug_near + 56
    top_lanes = (FAR_Y - 42, FAR_Y - 60)
    bottom_lanes = (plug_far_y + 42, plug_far_y + 60)
    columns = {"L": (-1.6, -3.0), "R": (67.9, 69.3)}

    segs: dict[str, list[Seg]] = {}
    for g, track in zip(gpios, order):
        i, k = at[g]
        hp, pp = pinmap.HEADER_PIN[g], pinmap.PMOD_PIN[k]
        t, b, y = mm(layout.top[g]), mm(layout.bottom[g]), TRACK_Y + track * TRACK_PITCH
        s = [("H", FAR_Y, hx(hp), t), ("V", t, FAR_Y, y)] if header_far(hp) else [("V", t, NEAR_Y, y)]
        s.append(("H", y, t, b))
        s += [("V", b, y, plug_far_y), ("H", plug_far_y, b, px(i, pp))] if plug_far(pp) else [("V", b, y, plug_near)]
        segs[f"s{g}"] = s
    signals = dict(segs)
    marked = [(x, y) for x, y, a, b in meetings(signals) if at[int(a[1:])][0] == at[int(b[1:])][0]]
    if len(meetings(signals)) != layout.crossings or len(marked) != layout.self_crossings:
        raise SystemExit(f"{case.key}: drawn with {len(meetings(signals))} crossings, {len(marked)} of them "
                         f"self-crossings; counted {layout.crossings} and {layout.self_crossings}")

    # The rails: GND from an outer-row header pin round one end of the board to every
    # plug's GND pins, 3V3 round an end to every jumper; a plug's VCC pins to its jumper.
    jumper_x = [labels.JUMPER_X[p.jumper] + mm(SHIFT) for p in pinmap.PLUGS]
    for i in range(len(pinmap.PLUGS)):
        segs[f"VCC{i}"] = [("V", px(i, pinmap.PMOD_VCC[0]), plug_near, plug_far_y),
                           ("H", plug_near, px(i, pinmap.PMOD_VCC[1]), jumper_x[i])]

    def rail(pin, end, top_lane, column, bottom_lane, targets, through):
        xc, yt, yb = columns[end][column], top_lanes[top_lane], bottom_lanes[bottom_lane]
        xs = targets + [xc]
        return [("V", hx(pin), yt, FAR_Y), ("H", yt, hx(pin), xc), ("V", xc, yt, yb), ("H", yb, min(xs), max(xs))] + \
               [("V", x, plug_near if through else plug_far_y, yb) for x in targets]

    gnd_x = [px(i, pinmap.PMOD_GND[0]) for i in range(len(pinmap.PLUGS))]
    best = None
    for gnd_pin, v33_pin in itertools.product([p for p in sorted(pinmap.HEADER_GND) if header_far(p)], sorted(pinmap.HEADER_3V3)):
        for gnd_end, v33_end, tl, cl, bl in itertools.product("LR", "LR", (0, 1), (0, 1), (0, 1)):
            trial = dict(segs, GND=rail(gnd_pin, gnd_end, tl, cl, bl, gnd_x, True),
                         V33=rail(v33_pin, v33_end, 1 - tl, 1 - cl, 1 - bl, jumper_x, False))
            if overlap(trial):
                continue
            n = len(meetings(trial))
            if best is None or n < best[0]:
                best = (n, trial)
    with_rails, segs = best

    X = lambda x: MARGIN + x * SCALE
    width, height = int(2 * MARGIN + 66.3 * SCALE), bottom_lanes[1] + 105
    colour = lambda net: PLUG_COLOUR[at[int(net[1:])][0]] if net[0] == "s" else \
        RAIL_COLOUR["GND" if net == "GND" else "3V3" if net == "V33" else "VCC"]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="DejaVu Sans" font-size="15">',
         f'<rect width="{width}" height="{height}" fill="white"/>',
         f'<text x="30" y="30" font-size="21" font-weight="bold">Pi header to Pmod plugs, every pin drawn, one line a gap: {case.title}</text>',
         f'<text x="30" y="55">{layout.self_crossings} self-crossings marked: two signals of the same plug ('
         + ", ".join(f"{p.name.split()[0]} {n}" for p, n in zip(pinmap.PLUGS, layout.inside))
         + f'). Not marked: {layout.between} between plugs and {with_rails - layout.crossings} with GND and 3V3.</text>']
    for net, ss in segs.items():
        w = 3 if net[0] == "s" else 5
        for s in ss:
            x1, y1, x2, y2 = (X(s[2]), s[1], X(s[3]), s[1]) if s[0] == "H" else (X(s[1]), s[2], X(s[1]), s[3])
            o.append(f'<line x1="{x1:.1f}" y1="{y1}" x2="{x2:.1f}" y2="{y2}" stroke="{colour(net)}" stroke-width="{w}" stroke-linecap="round"/>')
    for x, y in marked:
        o.append(f'<circle cx="{X(x):.1f}" cy="{y}" r="4.5" fill="#ffe14d" stroke="black" stroke-width="1.5"/>')

    def dot(x, y, c, ring=False):
        o.append(f'<circle cx="{X(x):.1f}" cy="{y}" r="9" fill="{"white" if ring else c}" stroke="{c}" stroke-width="2"/>')

    for pin in range(1, 41):
        x, y = hx(pin), FAR_Y if header_far(pin) else NEAR_Y
        g = pinmap.GPIO_OF_PIN.get(pin)
        if g in at:
            i, k = at[g]
            c, name = PLUG_COLOUR[i], f"{labels.SHORT[pinmap.PLUGS[i].bank]}{k}"
            dot(x, y, c)
            if g in HELD:
                o.append(f'<rect x="{X(x) - 12:.1f}" y="{y - 12}" width="24" height="24" fill="none" stroke="black" stroke-width="2"/>')
            if header_far(pin):
                o.append(f'<text x="{X(x):.1f}" y="{y - 16}" font-size="11" text-anchor="middle" fill="{c}">{name}</text>')
            else:
                o.append(f'<text x="{X(x) + 5:.1f}" y="{y + 24}" font-size="10" fill="{c}">{name}</text>')
        elif g is None:
            dot(x, y, RAIL_COLOUR[pinmap.header_name(pin)])
        else:
            dot(x, y, "#aaa", True)
    for i, plug in enumerate(pinmap.PLUGS):
        for pin in range(1, 13):
            c = RAIL_COLOUR["GND"] if pin in pinmap.PMOD_GND else RAIL_COLOUR["VCC"] if pin in pinmap.PMOD_VCC else PLUG_COLOUR[i]
            dot(px(i, pin), plug_far_y if plug_far(pin) else plug_near, c)
        dot(jumper_x[i], plug_near, RAIL_COLOUR["VCC"])
        dot(jumper_x[i], plug_far_y, RAIL_COLOUR["3V3"])
        o.append(f'<text x="{X(jumper_x[i]) + 15:.1f}" y="{(plug_near + plug_far_y) / 2 + 5:.0f}" font-size="11" fill="#555">{plug.jumper}</text>')
        o.append(f'<text x="{X(px(i, 1) + 2.54 * 2.5):.1f}" y="{bottom_lanes[1] + 32}" text-anchor="middle" '
                 f'font-weight="bold" fill="{PLUG_COLOUR[i]}">{plug.name} {plug.bank}</text>')
    x, y = 30, height - 22
    for name, c in (("GND", RAIL_COLOUR["GND"]), ("3V3", RAIL_COLOUR["3V3"]), ("5V (pins only)", RAIL_COLOUR["5V"]),
                    ("plug VCC (to its jumper)", RAIL_COLOUR["VCC"])):
        o.append(f'<line x1="{x}" y1="{y}" x2="{x + 40}" y2="{y}" stroke="{c}" stroke-width="5"/><text x="{x + 50}" y="{y + 5}">{name}</text>')
        x += 100 + 9 * len(name)
    o.append(f'<circle cx="{x + 5}" cy="{y}" r="4.5" fill="#ffe14d" stroke="black" stroke-width="1.5"/><text x="{x + 18}" y="{y + 5}">self-crossing</text>')
    o.append(f'<rect x="{x + 150}" y="{y - 9}" width="18" height="18" fill="none" stroke="black" stroke-width="2"/>'
             f'<text x="{x + 176}" y="{y + 5}">hardware UART or SPI pin: bit held</text>')
    o.append(f'<text x="{width - 30}" y="{y + 5}" text-anchor="end" fill="#555">rings: GPIO pins with no line here</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


# ---------------------------------------------------------------- the page

def page(layouts: dict[str, Layout]) -> str:
    names = [p.name.split()[0] for p in pinmap.PLUGS]
    o = ["# Trace crossings between the Pi header and the Pmod plugs", "",
         "These diagrams ask how far the choice of GPIO for each Tiny Tapeout signal",
         "can untangle the board. The first is the board as built, with",
         "[the pin map](pin-map.md) it has now. The second is every bank on the GPIOs it",
         "had before the plugs were put in the demoboard's order, and the third the fewest",
         "crossings any allocation reaches; neither is applied.", "",
         "This page and its diagrams are written by",
         "[`scripts/crossings.py`](../scripts/crossings.py): run `scripts/kicad10.sh crossings`.", "",
         "## How to read a diagram", "",
         "- Every pin of the 40-pin header and of the three plugs is drawn at its real",
         "  position along the board.",
         "- Each signal is one vertical line from its header pin, one horizontal track,",
         "  and one vertical line to its plug pin.",
         "- A line to a pin in the far row passes through the gap left or right of its",
         "  column, and a gap takes one line at most.",
         "- A yellow dot marks a self-crossing: two signals of the same plug crossing.",
         "  Crossings between plugs, and with GND and 3V3, are counted but not marked.",
         "- A black square marks a GPIO held on its bit by a hardware block: the two",
         "  UARTs and the SPI slave.", "",
         "The counts are the fewest possible for each pin map under these rules. On the",
         "real board a crossing is a change of layer, not a short.", "",
         "## What every pin map keeps", "",
         "- A plug carries one Tiny Tapeout bank, bit *n* on the Pmod pin of bit *n*,",
         "  and the plugs stay where they are.",
         "- GPIO 0 and 1 are the ID EEPROM's.",
         "- A hardware UART's TX is `ui_in[3]` and its RX `uo_out[4]`; the other's are",
         "  `ui_in[7]` and `uo_out[0]`. The two UARTs may trade places, which improved",
         "  none of the cases.",
         "- The SPI slave is on `uio[0]` to `uio[3]`.", "",
         "## Results", "",
         "| Pin map | Crossings | Between plugs | Self-crossings | " + " | ".join(names) + " |",
         "|---|---|---|---|" + "---|" * len(names)]
    for case in CASES:
        lay = layouts[case.key]
        o.append(f"| {case.title[0].upper()}{case.title[1:]} | {lay.crossings} | {lay.between} | {lay.self_crossings} | "
                 + " | ".join(str(n) for n in lay.inside) + " |")
    for case in CASES:
        title = case.title[0].upper() + case.title[1:]
        o += ["", f"## {title}", "", case.note, ""]
        o += ["| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |", "|---|---|---|---|---|---|---|---|---|"]
        o += [f"| {name} | " + " | ".join(str(g) for g in row) + " |" for name, row in zip(names, case.gpio)]
        o.append("")
        o.append(f"![{title}](crossings/{case.key}.svg)")
    return "\n".join(o) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing: fail if the page or a diagram would change")
    ap.add_argument("--solve", action="store_true", help="minimise every case afresh and compare with CASES")
    ap.add_argument("--seconds", type=float, default=600.0, help="the solver's time for each step of --solve")
    args = ap.parse_args()
    status = 0
    layouts = {}
    for case in CASES:
        for broken in broken_rules(case):
            print(f"{case.key}: {broken}")
            status = 1
        layouts[case.key] = lay = count(case.gpio)
        print(f"{case.key}: {lay.self_crossings} self-crossings {lay.inside}, {lay.between} between plugs")
        if args.solve and case.optimised:
            gmap, least_self, least_all = optimise(case, args.seconds, case.all_first)
            again = count(gmap)                       # the solver's own map, counted the other way
            print(f"  solver: {least_self} self-crossings, {least_all} crossings, with")
            print("    gpio=(" + ", ".join("(" + ", ".join(map(str, row)) + ")" for row in gmap) + ")")
            if (again.self_crossings, again.crossings) != (least_self, least_all):
                print(f"  the solver's map counts as {again.self_crossings} and {again.crossings}")
                status = 1
            if (lay.self_crossings, lay.crossings) != (least_self, least_all):
                print(f"  the map in CASES has {lay.self_crossings} and {lay.crossings}: not the least")
                status = 1
    files = {IMAGES / f"{case.key}.svg": draw(case, layouts[case.key]) for case in CASES}
    files[PAGE] = page(layouts)
    for path, text in files.items():
        if args.check:
            if not path.exists() or path.read_text() != text:
                print(f"{path.relative_to(ROOT)} is not what scripts/crossings.py writes: run scripts/kicad10.sh crossings")
                status = 1
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
    print("crossings: " + ("OK" if status == 0 else "FAILED"))
    return status


if __name__ == "__main__":
    sys.exit(main())
