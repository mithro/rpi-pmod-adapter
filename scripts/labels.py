"""The board's silk labels, from the pin map: what each hole and pad carries.

Every label is (text, x', y', angle, justify, size) in the tab frame.  The
socket's forty holes get two bands of text turned upright below the even
row, the nearer band the even pins' and the farther the odd pins', each
the Tiny Tapeout signal and the BCM GPIO ("ui0 G16"); a plug's pads get
the signal above the pin 1-6 row and below the 7-12 row; each jumper says
what its two pins are; the tab names the EEPROM and the test point.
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
#: The jumpers' reference text, moved from above them (where the socket's
#: label bands are) to below.
JUMPER_REF_Y = 7.2
#: The jumpers: pin 1 (the plug's VCC) at y' 12.0, pin 2 (3V3) 2.54 below.
JUMPER_X = {"JP1": 19.20, "JP2": 42.10, "JP3": 62.90}
JUMPER_Y = (12.0, 9.46)
LEGEND_X = 61.5
TITLE = ("RPi Pmod adapter v0", -9.35, 1.4)

SMALL, SMALL_STROKE = 0.8, 0.12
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


def labels() -> list[tuple[str, float, float, float, str, float]]:
    out = []
    for pin in range(1, 41):
        x, _ = socket_pin_at(pin)
        y = BAND_ODD_Y if pin % 2 else BAND_EVEN_Y
        out.append((socket_pin_text(pin), x, y, 90, "center", SMALL))
    out.append(("pins 1-39", LEGEND_X, BAND_ODD_Y, 0, "center", SMALL))
    out.append(("pins 2-40", LEGEND_X, BAND_EVEN_Y, 0, "center", SMALL))
    out.append(("G = GPIO", LEGEND_X, (BAND_ODD_Y + BAND_EVEN_Y) / 2, 0, "center", SMALL))
    for i, plug in enumerate(pinmap.PLUGS):
        for pin in range(1, 13):
            x, _ = plug_pin_at(i, pin)
            out.append((plug_pin_text(plug, pin), x, PLUG_LABEL_Y[0 if pin <= 6 else 1], 0, "center", SMALL))
        centre = PLUG_PIN1_X[i] - PITCH * 2.5
        out.append((f"{plug.name} {plug.bank} ({SHORT[plug.bank]})", centre, PLUG_TITLE_Y, 0, "center", PLUG_TITLE_SIZE))
        x = JUMPER_X[plug.jumper]
        if plug.jumper == "JP3":   # the last jumper is at the board's end: label it on its left
            out.append((plug.vcc_net, x - 1.7, JUMPER_Y[0], 0, "right", SMALL))
            out.append(("3V3", x - 1.7, JUMPER_Y[1], 0, "right", SMALL))
        else:
            out.append((plug.vcc_net, x + 1.7, JUMPER_Y[0], 0, "left", SMALL))
            out.append(("3V3", x + 1.7, JUMPER_Y[1], 0, "left", SMALL))
    out.append(("WP", -4.9, 9.5, 0, "right", SMALL))      # JP4 pin 1
    out.append(("GND", -4.9, 6.96, 0, "right", SMALL))    # JP4 pin 2
    out.append(("WP", -14.9, 4.0, 0, "left", SMALL))      # TP1
    out.append(("ID EEPROM", -10.0, 20.9, 0, "center", SMALL))
    out.append((TITLE[0], TITLE[1], TITLE[2], 0, "center", TITLE_SIZE))
    return out


if __name__ == "__main__":
    for text, x, y, angle, justify, size in labels():
        print(f"{text!r:24} ({x:6.2f}, {y:5.2f}) {angle:3g} {justify:6} {size}")
