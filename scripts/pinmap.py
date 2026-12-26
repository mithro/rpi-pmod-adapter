"""The pin map: which Raspberry Pi GPIO carries which Tiny Tapeout signal,
on which pin of which Pmod plug.

This is the one place the allocation is written down.  The schematic, the
board's nets and the checks all read it from here; docs/pin-map.md explains
why each GPIO is where it is (the SPI slave, the UARTs, the PIO windows).

The Pi is the peripheral: it emulates the Pmod devices a Tiny Tapeout design
talks to, so each plug matches one Tiny Tapeout bank.
"""

from __future__ import annotations

from dataclasses import dataclass

#: BCM GPIO number -> pin number on the 40-pin header.
HEADER_PIN = {
    0: 27, 1: 28, 2: 3, 3: 5, 4: 7, 5: 29, 6: 31, 7: 26, 8: 24, 9: 21,
    10: 19, 11: 23, 12: 32, 13: 33, 14: 8, 15: 10, 16: 36, 17: 11, 18: 12,
    19: 35, 20: 38, 21: 40, 22: 15, 23: 16, 24: 18, 25: 22, 26: 37, 27: 13,
}
HEADER_3V3 = (1, 17)
HEADER_5V = (2, 4)
HEADER_GND = (6, 9, 14, 20, 25, 30, 34, 39)

#: GPIO 0 and 1 are the HAT ID EEPROM's I2C bus and nothing else.
ID_EEPROM = {0: "ID_SD", 1: "ID_SC"}
#: GPIO 2 and 3 are left open.
OPEN = (2, 3)

#: Header pin -> BCM GPIO.
GPIO_OF_PIN = {pin: g for g, pin in HEADER_PIN.items()}
#: The function the Pi's pinout names beside a GPIO on the header
#: (raspberrypi.com, "GPIO and the 40-pin header"); the others are
#: named by their GPIO number alone.  Written "GPIO2/SDA": a pin name
#: cannot hold a space.
GPIO_FUNCTION = {
    0: "ID_SD", 1: "ID_SC", 2: "SDA", 3: "SCL", 4: "GPCLK0", 7: "CE1", 8: "CE0", 9: "MISO",
    10: "MOSI", 11: "SCLK", 12: "PWM0", 13: "PWM1", 14: "TXD", 15: "RXD", 18: "PCM_CLK",
    19: "PCM_FS", 20: "PCM_DIN", 21: "PCM_DOUT",
}


def header_name(pin: int) -> str:
    """What the Pi's pinout calls header pin ``pin``: its rail, or its GPIO
    with the function named beside it."""
    if pin in HEADER_3V3:
        return "3V3"
    if pin in HEADER_5V:
        return "5V"
    if pin in HEADER_GND:
        return "GND"
    g = GPIO_OF_PIN[pin]
    return f"GPIO{g}/{GPIO_FUNCTION[g]}" if g in GPIO_FUNCTION else f"GPIO{g}"

#: Pmod pin carrying each bit of a bank: bits 0-3 on the top row, 4-7 on the
#: bottom row; pins 5, 6, 11 and 12 are GND, VCC, GND, VCC.
PMOD_PIN = (1, 2, 3, 4, 7, 8, 9, 10)
PMOD_GND = (5, 11)
PMOD_VCC = (6, 12)


@dataclass(frozen=True)
class Plug:
    ref: str
    name: str
    bank: str
    net: str                 # net name prefix; bit n is f"{net}{n}"
    gpio: tuple[int, ...]    # bit 0..7 -> BCM GPIO
    vcc_net: str             # the plug's VCC pins, behind the jumper
    jumper: str              # the 2-pin header that joins vcc_net to 3V3

    def bit_net(self, bit: int) -> str:
        return f"{self.net}{bit}"


#: Left to right along the plug edge as the board is drawn.  The board
#: meets a Tiny Tapeout demoboard edge to edge, half a turn from it, so
#: J4 goes into the demoboard's leftmost host and J2 into its rightmost:
#: the demoboard reads INPUT (ui_in), BIDIR (uio), OUTPUT (uo_out) along
#: its edge, on v2.1.2 and on v3.4 alike.
PLUGS = (
    Plug("J2", "Out Pmod", "uo_out", "UO_OUT", (5, 26, 16, 25, 15, 21, 20, 19), "VCC_OUT", "JP1"),
    Plug("J3", "Bidir Pmod", "uio", "UIO", (8, 10, 9, 11, 13, 12, 6, 7), "VCC_BIDIR", "JP2"),
    Plug("J4", "In Pmod", "ui_in", "UI_IN", (24, 23, 18, 14, 22, 27, 17, 4), "VCC_IN", "JP3"),
)


def gpio_nets() -> dict[int, str]:
    """BCM GPIO -> the net it carries, for every GPIO with one."""
    nets = dict(ID_EEPROM)
    for plug in PLUGS:
        for bit, g in enumerate(plug.gpio):
            nets[g] = plug.bit_net(bit)
    return nets


def check() -> None:
    """Every GPIO 0-27 is on exactly one net or deliberately open; no GPIO
    is shared across plugs."""
    seen: dict[int, str] = {}
    for g, net in list(ID_EEPROM.items()) + [
        (g, plug.bit_net(bit)) for plug in PLUGS for bit, g in enumerate(plug.gpio)
    ]:
        if g in seen:
            raise ValueError(f"GPIO{g} on both {seen[g]} and {net}")
        seen[g] = net
    for plug in PLUGS:
        if len(plug.gpio) != len(PMOD_PIN):
            raise ValueError(f"{plug.ref} lists {len(plug.gpio)} GPIOs for {len(PMOD_PIN)} bits")
    missing = sorted(set(range(28)) - set(seen) - set(OPEN))
    if missing:
        raise ValueError(f"GPIO with no net and not listed as open: {missing}")
    if set(seen) & set(OPEN):
        raise ValueError("an open GPIO is also on a net")
    assert set(HEADER_PIN.values()) | set(HEADER_3V3) | set(HEADER_5V) | set(HEADER_GND) == set(range(1, 41))


check()
