"""The board's silk labels, from the pin map: what each hole and pad carries.

Every label is (text, x', y', angle, justify, size, side) in the tab
frame, the side "F" or "B".  The socket's forty holes get two bands of
text turned upright below the even row, the nearer band the even pins'
and the farther the odd pins', each the Tiny Tapeout signal the Pi's
pin carries ("ui0") or the rail; a plug's pads get the Pi's GPIO
("G16") below the pin 1-6 row and above the 7-12 row, and the plug
its Tiny Tapeout name; each jumper's pins say what they are.  Every
rail label is marked out, GND knocked out and VCC, 3V3 and 5V boxed
(rail_kind), and the front carries the version as git describes it.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import pinmap

#: The socket's pin 1 and the pitch, tab frame: odd pins along y' 26.99
#: from x' 57.32 leftwards, even pins below each at y' 24.45, every one
#: on a node of the routing grid.
SOCKET_PIN1 = (57.32, 26.99)
SOCKET_ROWS = (26.99, 24.45)
PITCH = 2.54
#: The two label bands below the socket, y' of each band's centre: three
#: characters at 0.8 run about 2.4, the even band just clear of the
#: pads and the odd band of it and of the pull-ups' pads below.
BAND_EVEN_Y, BAND_ODD_Y = 22.3, 19.7
#: The plugs' pad 6 x', the right end of each field, pad 1 five pitches
#: left (make_pcb.py's routing grid, columns 10, 28 and 46: x' = 1.44 +
#: 1.27 c), the rows, and the label lines beside each row.
PLUG_X = tuple(round(1.44 + 1.27 * c, 2) for c in (10, 28, 46))
PLUG_ROWS = (2.86, 5.40)
#: The label lines and the title above the 7-12 row's: every piece of
#: silk SILK_CLEARANCE or more from every pad, from the board's edge and
#: from every other piece of silk, which KiCad's DRC checks (the
#: project's min_silk_clearance and rpi-pmod-adapter.kicad_dru).  The
#: tallest thing on a line is a GND block, 0.767 above and below the
#: line, and a rail's box, 0.776 above (see RAIL_BOX_GAP): the 1-6 row's
#: line is that far and the clearance below the pads' lower edge (2.01),
#: which leaves the blocks 0.31 in from the plug edge; the 7-12 row's
#: line as far above the pads' upper edge (6.25), and the title above
#: the blocks' tops by more than the clearance.
SILK_CLEARANCE = 0.15
PLUG_LABEL_Y = (1.08, 7.18)
#: A plug's title, drawn as the Tiny Tapeout demoboard draws the title
#: of the host the plug goes into (its board file, v3.4, round J14):
#: * the bank's word ("INPUT") 2.0 high and 2.3 wide, bold, 0.4 thick,
#:   knocked out of a solid block;
#: * the bank's name ("ui_in") 1.2 high and 1.4 wide, bold, 0.28 thick,
#:   between the block and the pins, its end at the frame's leg;
#: * a frame 0.15 thick round the lot, open towards the board's edge:
#:   a leg 0.9 outside pad 1's column (0.54 from the board's edge at
#:   the first plug) and one 1.3 outside pad 6's, the
#:   corners R1, the block in the corner at pad 1's end with the corner
#:   filled in round it;
#: * a solid bar 2.6 wide behind the two GND pads, from one GND label's
#:   block to the other's.
#: Here the plugs hang at the board's edge, so the stack runs inwards
#: from the pads: the pad labels, the name, the block, the frame's far
#: side.  The leg at pad 6's end starts FRAME_LEG_Y from the edge, 1.2
#: past the pads' row as on the demoboard; the one at pad 1's end only
#: beside the name, clear of the three-character pad label there.
#: make_pcb.py sets the block and the name by their ink: the x' here is
#: the leg at pad 1's end, the y' the pad-side edge of each.
PLUG_BANK_Y, PLUG_TITLE_Y = 8.1, 9.85
FRAME_DX = (0.9, 1.3)                # outside pad 1's column, outside pad 6's
FRAME_RADIUS, FRAME_STROKE = 1.0, 0.15
FRAME_LEG_Y = (8.1, 6.6)             # where the leg at pad 1's end starts, and pad 6's
FRAME_BLOCK_IN, FRAME_NAME_IN = 0.9, 0.4    # the block's end and the name's, in from the leg
PLUG_TITLE_BOX, PLUG_TITLE_STROKE = (2.3, 2.0), 0.4
PLUG_BANK_SIZE, PLUG_BANK_STROKE = (1.4, 1.2), 0.28
GND_BAR_WIDTH = 2.6
#: The bar stays this far from the opening in the mask round each GND
#: pad (the project's rule asks 0.15), and the two GND labels it joins
#: are drawn with this stroke: the silk clearance, which the silk
#: inside the D then keeps from the block round it.
GND_BAR_PAD_GAP, GND_BAR_LABEL_STROKE = 0.16, 0.16
GND_BAR_Y = (1.55, 6.71)             # into each GND label's block (they reach 1.63 and 6.63) so the three are one
TT_TITLE = {"ui_in": "INPUT", "uio": "BIDIR", "uo_out": "OUTPUT"}
#: The VCC jumpers stand in the plug rows at x' here, right of each plug:
#: pin 1 (the plug's VCC) in the inner row, pin 2 (3V3) in the outer,
#: nearest the plug edge; so they are labelled as the plug pads are,
#: "VCC" above and "3V3" below, each the clearance and a little more
#: from the jumper's own outline (y' 1.48 to 6.78, drawn 0.12 wide; a
#: capital's ink reaches 0.496 above its line and 0.424 below), and
#: the reference stands upright between the jumper and the plug.  The
#: plug's own reference is on the back, upright in the same gap,
#: half-way between the plug's outline and the jumper's pads.
JUMPER_X = {"JP1": 17.95, "JP2": 40.81, "JP3": 63.67}
JUMPER_LABEL_Y = (7.53, 0.78)   # turned half a turn, a capital's ink reaches 0.496 below its line and 0.424 above
JUMPER_REF_DX, JUMPER_REF_Y = -2.2, 4.13
PLUG_REF_DX, PLUG_REF_Y = -2.0, 8.3    # on the back above the plug's body, clear of the jumper beside it
#: The write-protect jumper, on the front below the EEPROM, lying along
#: routing row 5 (y' 11.75) between the frames of the Out and Bidir
#: plugs' titles: pin 1 (WP) at x' 20.49, pin 2 (GND) to its left;
#: named "WP" above pin 1, clear of the jumper's outline (up to y'
#: 13.08) and below the socket's label bands, the reference beside it
#: above pin 2.  It takes no socket pin's label.
JP4_X, JP4_Y = 20.49, 11.75
JP4_PINS = ()
JP4_LABEL_Y = 13.98
JP4_REF_AT = (17.95, 13.98)    # above pin 2, beside "WP" above pin 1
#: Reference texts moved from where their libraries put them, and sized
#: as the labels: (x', y', angle, size).  U1's on its body.
SMALL, SMALL_STROKE = 0.8, 0.12
#: The rails stand out from the signals: a "GND" label is knocked out (a
#: solid block with the letters cut from it) and a "VCC", "3V3" or "5V"
#: label boxed, both as high as the signals' labels but condensed
#: (width, height) so that a plug's GND and VCC labels, 2.54 apart, do
#: not touch.  KiCad's knockout block reaches 0.09 past the text's
#: bounding box, which is far taller than the letters; the drawn box is
#: fitted to the letters' ink instead, RAIL_BOX_GAP of bare board
#: between the ink and the box's stroke on every side, a hair more than
#: the clearance so that DRC's rounding passes it.  A jumper's labels
#: name its two sides, not a connector's pins, and stay plain: there is
#: no room for a box between the jumper's outline and the plug edge.
RAIL_SIZE, RAIL_BOX_GAP = (0.6, 0.8), 0.16
RAILS = {"GND": "gnd", "VCC": "vcc", "3V3": "vcc", "5V": "vcc"}
#: The version on the front, left-justified in the clear strip between
#: the plugs' titles and the socket's label bands: KiCad's text variable
#: GIT_DESCRIBE, which every kicad-cli export kicad10.sh runs resolves
#: from git describe (scripts/describe.py, -D GIT_DESCRIBE=...), so the
#: board file itself does not change with the commit it is committed in.
DESCRIBE = ("${GIT_DESCRIBE}", 57.0, 15.0, 0, "left", SMALL, "F")   # turned with the front: it runs from x' 57 down to 40
#: The room the version is given on the silk, mm from its left end: the
#: board file holds the variable's name, not the text an export puts
#: there ("v0.0-123-g0123abc-dirty", 0.69 a character), and the router
#: keeps vias out from under the whole of it.
DESCRIBE_ROOM = 17.0
#: References drawn on the front though the part is on the back: the
#: jumpers', beside the names of their pins.
FRONT_REFS = ("JP1", "JP2", "JP3", "JP4")
REF_AT = {"JP1": (JUMPER_X["JP1"] + JUMPER_REF_DX, JUMPER_REF_Y, 270, SMALL),
          "JP2": (JUMPER_X["JP2"] + JUMPER_REF_DX, JUMPER_REF_Y, 270, SMALL),
          "JP3": (JUMPER_X["JP3"] + JUMPER_REF_DX, JUMPER_REF_Y, 270, SMALL),
          "JP4": (JP4_REF_AT[0], JP4_REF_AT[1], 180, SMALL),
          "J2": (PLUG_X[0] + PLUG_REF_DX, PLUG_REF_Y, 0, SMALL),
          "J3": (PLUG_X[1] + PLUG_REF_DX, PLUG_REF_Y, 0, SMALL),
          "J4": (PLUG_X[2] + PLUG_REF_DX, PLUG_REF_Y, 0, SMALL),
          "U1": (24.3, 17.465, 0, SMALL)}
#: The holes' references would sit over the edge and say nothing; the
#: cluster's passives have no room for theirs at a legible size (the
#: assembly drawing names them).
HIDDEN_REFS = ("H1", "H2", "R1", "R2", "R3")
LEGEND_X = 61.5
LEGEND_Y = (19.3, 20.6, 21.9)   # "pins 1-39", "G = GPIO", "pins 2-40"
#: The title on the back right of the EEPROM cluster, and the EEPROM
#: named on the back under it, below the write-protect jumper's pads.
TITLE = ("RPi Pmod adapter v0", 44.0, 15.0, 0, "B")
EEPROM_LABEL = ("ID EEPROM", 26.0, 11.0, 0, "B")

TITLE_SIZE, TITLE_STROKE = 1.0, 0.15
PLUG_TITLE_SIZE = 0.8   # at 0.9 the Out Pmod's title reaches the EEPROM's pads

SHORT = {"ui_in": "ui", "uo_out": "uo", "uio": "io"}


def rail_kind(text: str) -> str | None:
    """"gnd" for a GND label, "vcc" for a VCC, 3V3 or 5V one, else None."""
    return RAILS.get(text)


def label(text: str, x: float, y: float, angle: float, justify: str, side: str = "F"):
    """A label's tuple, sized as a rail's or a signal's."""
    return (text, x, y, angle, justify, RAIL_SIZE if rail_kind(text) else SMALL, side)


def socket_pin_text(pin: int) -> str:
    """What the Pi's header pin carries on this board."""
    if pin in pinmap.HEADER_3V3:
        return "3V3"
    if pin in pinmap.HEADER_5V:
        return "5V"
    if pin in pinmap.HEADER_GND:
        return "GND"
    gpio = next(g for g, p in pinmap.HEADER_PIN.items() if p == pin)
    if gpio in pinmap.ID_EEPROM:
        return pinmap.ID_EEPROM[gpio][3:]   # ID_SD -> SD
    if gpio in pinmap.OPEN:
        return "nc"
    for plug in pinmap.PLUGS:
        if gpio in plug.gpio:
            return f"{SHORT[plug.bank]}{plug.gpio.index(gpio)}"
    raise ValueError(f"header pin {pin} is unaccounted for")


def socket_pin_at(pin: int) -> tuple[float, float]:
    return SOCKET_PIN1[0] - PITCH * ((pin - 1) // 2), SOCKET_ROWS[(pin - 1) % 2]


def plug_pin_text(plug: pinmap.Plug, pin: int) -> str:
    """The Pi's GPIO a plug pad goes to, or the rail."""
    if pin in pinmap.PMOD_GND:
        return "GND"
    if pin in pinmap.PMOD_VCC:
        return "VCC"
    return f"G{plug.gpio[pinmap.PMOD_PIN.index(pin)]}"


def plug_pin_at(index: int, pin: int) -> tuple[float, float]:
    row = 0 if pin <= 6 else 1
    return PLUG_X[index] - PITCH * (5 - (pin - 1) % 6), PLUG_ROWS[row]


def labels() -> list[tuple[str, float, float, float, str, float, str]]:
    out = []
    for pin in range(1, 41):
        if pin in JP4_PINS:
            continue        # the write-protect jumper stands there
        x, _ = socket_pin_at(pin)
        y = BAND_ODD_Y if pin % 2 else BAND_EVEN_Y
        out.append(label(socket_pin_text(pin), x, y, 90, "center"))
    out.append(("pins 1-39", LEGEND_X, LEGEND_Y[0], 0, "center", SMALL, "F"))
    out.append(("G = GPIO", LEGEND_X, LEGEND_Y[1], 0, "center", SMALL, "F"))
    out.append(("pins 2-40", LEGEND_X, LEGEND_Y[2], 0, "center", SMALL, "F"))
    for i, plug in enumerate(pinmap.PLUGS):
        for pin in range(1, 13):
            x, _ = plug_pin_at(i, pin)
            out.append(label(plug_pin_text(plug, pin), x, PLUG_LABEL_Y[0 if pin <= 6 else 1], 0, "center"))
        end = PLUG_X[i] - PITCH * 5 - FRAME_DX[0]
        out.append((plug.bank, end, PLUG_BANK_Y, 0, "left", PLUG_BANK_SIZE, "F"))
        out.append((TT_TITLE[plug.bank], end, PLUG_TITLE_Y, 0, "left", PLUG_TITLE_BOX, "F"))
        x = JUMPER_X[plug.jumper]
        out.append(("VCC", x, JUMPER_LABEL_Y[0], 0, "center", SMALL, "F"))   # pin 1, the plug's VCC
        out.append(("3V3", x, JUMPER_LABEL_Y[1], 0, "center", SMALL, "F"))   # pin 2
    out.append(("WP", JP4_X, JP4_LABEL_Y, 0, "center", SMALL, "F"))        # JP4
    out.append((EEPROM_LABEL[0], EEPROM_LABEL[1], EEPROM_LABEL[2], EEPROM_LABEL[3], "center", SMALL, EEPROM_LABEL[4]))
    out.append((TITLE[0], TITLE[1], TITLE[2], TITLE[3], "center", TITLE_SIZE, TITLE[4]))
    out.append(DESCRIBE)
    # The front reads the way the demoboard's silk does when the plugs are
    # in its hosts: plug edge up, so every front label is turned half a turn.
    return [(t, x, y, (a + 180) % 360 if side == "F" else a, j, size, side) for t, x, y, a, j, size, side in out]


if __name__ == "__main__":
    for text, x, y, angle, justify, size, side in labels():
        print(f"{text!r:24} ({x:6.2f}, {y:5.2f}) {angle:3g} {justify:6} {size} {side}")
