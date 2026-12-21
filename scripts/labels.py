"""The board's silk labels, from the pin map: what each hole and pad carries.

Every label is (text, x', y', angle, justify, size, side) in the tab
frame, the side "F" or "B".  The
socket's forty holes get two bands of text turned upright below the even
row, the nearer band the even pins' and the farther the odd pins', each
the Tiny Tapeout signal and the BCM GPIO ("ui0 G16"); a plug's pads get
the signal above the pin 1-6 row and below the 7-12 row; each jumper's
pins say what they are, the test point what it is.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import pinmap

#: The socket's pin 1 and the pitch, tab frame: odd pins along y' 27.04
#: from x' 57.28 leftwards, even pins below each at y' 24.50.
SOCKET_PIN1 = (57.28, 27.04)
SOCKET_ROWS = (27.04, 24.50)
PITCH = 2.54
#: The two label bands below the socket, y' of each band's centre.
BAND_EVEN_Y, BAND_ODD_Y = 21.0, 15.95  # 7 characters at 0.8 run 4.9: clear of the pads and the jumpers' silk
#: The plugs' pad 1 x', the rows, and the label lines beside each row.
PLUG_PIN1_X = (14.14, 37.00, 59.86)
PLUG_ROWS = (5.40, 2.86)
PLUG_LABEL_Y = (6.9, 1.15)
PLUG_TITLE_Y = 8.3
#: The VCC jumpers stand in the plug rows at x' here: pin 1 (the plug's
#: VCC) in the outer row, pin 2 (3V3) in the inner; so they are labelled
#: as the plug pads are, "VCC" above and "3V3" below (a little further
#: out, clear of the jumper's own silk), and the reference stands
#: upright beside them: to the right, or left of the last, which ends
#: at the board's edge.
JUMPER_X = {"JP1": 17.95, "JP2": 40.81, "JP3": 63.67}
JUMPER_LABEL_Y = (7.35, 0.9)
JUMPER_REF_DX = {"JP1": 2.3, "JP2": 2.3, "JP3": -2.3}
#: The write-protect jumper, on the front left of the EEPROM's pull-ups:
#: pin 1 (WP) up, pin 2 (GND) below; each labelled on its left (the
#: plug's title is on its right), the reference below the jumper.  Its
#: test point further left, named on its left, the reference above.
JP4_X, JP4_Y = 20.49, (11.75, 9.21)
JP4_LABEL_X = 19.0
TP1_AT = (15.41, 11.75)
TP1_LABEL_X = 13.9
#: Reference texts moved from where their libraries put them, and sized
#: as the labels: (x', y', angle, size).  U1's on its body, on the back.
SMALL, SMALL_STROKE = 0.8, 0.12
REF_AT = {"JP1": (JUMPER_X["JP1"] + JUMPER_REF_DX["JP1"], 4.13, 90, SMALL),
          "JP2": (JUMPER_X["JP2"] + JUMPER_REF_DX["JP2"], 4.13, 90, SMALL),
          "JP3": (JUMPER_X["JP3"] + JUMPER_REF_DX["JP3"], 4.13, 90, SMALL),
          "JP4": (JP4_X, 6.9, 0, SMALL), "TP1": (TP1_AT[0], 9.9, 0, SMALL),
          "U1": (24.935, 18.1, 0, SMALL)}
#: The holes' references would sit over the edge and say nothing; the
#: cluster's passives have no room for theirs at a legible size (the
#: assembly drawing names them).
HIDDEN_REFS = ("H1", "H2", "R1", "R2", "R3", "C1")
LEGEND_X = 61.5
#: The title on the back, over the channel right of the EEPROM's
#: pull-ups, and the EEPROM named under its body.
TITLE = ("RPi Pmod adapter v0", 38.0, 11.0, 0, "B")
EEPROM_LABEL = ("ID EEPROM", 24.9, 13.9, 0, "B")

TITLE_SIZE, TITLE_STROKE = 1.0, 0.15
PLUG_TITLE_SIZE = 0.9

SHORT = {"ui_in": "ui", "uo_out": "uo", "uio": "io"}


def socket_pin_text(pin: int) -> str:
    """What the Pi's header pin carries on this board."""
    if pin in pinmap.HEADER_3V3:
        return "3V3"
    if pin in pinmap.HEADER_5V:
        return "5V nc"
    if pin in pinmap.HEADER_GND:
        return "GND"
    gpio = next(g for g, p in pinmap.HEADER_PIN.items() if p == pin)
    if gpio in pinmap.ID_EEPROM:
        return f"{pinmap.ID_EEPROM[gpio][3:]} G{gpio}"   # ID_SD -> SD
    if gpio in pinmap.OPEN:
        return f"G{gpio} nc"
    for plug in pinmap.PLUGS:
        if gpio in plug.gpio:
            return f"{SHORT[plug.bank]}{plug.gpio.index(gpio)} G{gpio}"
    raise ValueError(f"header pin {pin} is unaccounted for")


def socket_pin_at(pin: int) -> tuple[float, float]:
    return SOCKET_PIN1[0] - PITCH * ((pin - 1) // 2), SOCKET_ROWS[(pin - 1) % 2]


def plug_pin_text(plug: pinmap.Plug, pin: int) -> str:
    if pin in pinmap.PMOD_GND:
        return "GND"
    if pin in pinmap.PMOD_VCC:
        return "VCC"
    return f"{SHORT[plug.bank]}{pinmap.PMOD_PIN.index(pin)}"


def plug_pin_at(index: int, pin: int) -> tuple[float, float]:
    row = 0 if pin <= 6 else 1
    return PLUG_PIN1_X[index] - PITCH * ((pin - 1) % 6), PLUG_ROWS[row]


def labels() -> list[tuple[str, float, float, float, str, float, str]]:
    out = []
    for pin in range(1, 41):
        x, _ = socket_pin_at(pin)
        y = BAND_ODD_Y if pin % 2 else BAND_EVEN_Y
        out.append((socket_pin_text(pin), x, y, 90, "center", SMALL, "F"))
    out.append(("pins 1-39", LEGEND_X, BAND_ODD_Y, 0, "center", SMALL, "F"))
    out.append(("pins 2-40", LEGEND_X, BAND_EVEN_Y, 0, "center", SMALL, "F"))
    out.append(("G = GPIO", LEGEND_X, (BAND_ODD_Y + BAND_EVEN_Y) / 2, 0, "center", SMALL, "F"))
    for i, plug in enumerate(pinmap.PLUGS):
        for pin in range(1, 13):
            x, _ = plug_pin_at(i, pin)
            out.append((plug_pin_text(plug, pin), x, PLUG_LABEL_Y[0 if pin <= 6 else 1], 0, "center", SMALL, "F"))
        centre = PLUG_PIN1_X[i] - PITCH * 2.5
        out.append((f"{plug.name} {plug.bank} ({SHORT[plug.bank]})", centre, PLUG_TITLE_Y, 0, "center", PLUG_TITLE_SIZE, "F"))
        x = JUMPER_X[plug.jumper]
        out.append(("VCC", x, JUMPER_LABEL_Y[0], 0, "center", SMALL, "F"))   # pin 1, the plug's VCC
        out.append(("3V3", x, JUMPER_LABEL_Y[1], 0, "center", SMALL, "F"))   # pin 2
    out.append(("WP", JP4_LABEL_X, JP4_Y[0], 0, "right", SMALL, "F"))      # JP4 pin 1
    out.append(("GND", JP4_LABEL_X, JP4_Y[1], 0, "right", SMALL, "F"))     # JP4 pin 2
    out.append(("WP", TP1_LABEL_X, TP1_AT[1], 0, "right", SMALL, "F"))     # TP1
    out.append((EEPROM_LABEL[0], EEPROM_LABEL[1], EEPROM_LABEL[2], EEPROM_LABEL[3], "center", SMALL, EEPROM_LABEL[4]))
    out.append((TITLE[0], TITLE[1], TITLE[2], TITLE[3], "center", TITLE_SIZE, TITLE[4]))
    return out


if __name__ == "__main__":
    for text, x, y, angle, justify, size, side in labels():
        print(f"{text!r:24} ({x:6.2f}, {y:5.2f}) {angle:3g} {justify:6} {size} {side}")
