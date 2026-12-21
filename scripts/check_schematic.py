#!/usr/bin/env python3
"""Check a netlist exported from the schematic against scripts/pinmap.py.

Every net the pin map implies must hold exactly the pins it should and no
others; no other net may exist except the unconnected pins KiCad names
"unconnected-...".  Values and footprints are checked too.

Run: scripts/kicad10.sh check     (exports the netlist first)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import pinmap
import sexp
from sexp import find, find_all

NAME = "rpi-pmod-adapter"


def expected_nets() -> dict[str, set[tuple[str, str]]]:
    nets: dict[str, set[tuple[str, str]]] = {}

    def add(net: str, *nodes: tuple[str, int | str]) -> None:
        nets.setdefault(net, set()).update((ref, str(pin)) for ref, pin in nodes)

    for g, net in pinmap.ID_EEPROM.items():
        add(net, ("J1", pinmap.HEADER_PIN[g]))
    add("ID_SD", ("U1", 5), ("R1", 2))
    add("ID_SC", ("U1", 6), ("R2", 2))
    add("WP", ("U1", 7), ("R3", 2), ("JP4", 1), ("TP1", 1))
    for plug in pinmap.PLUGS:
        for bit, g in enumerate(plug.gpio):
            add(plug.bit_net(bit), ("J1", pinmap.HEADER_PIN[g]), (plug.ref, pinmap.PMOD_PIN[bit]))
        add(plug.vcc_net, *((plug.ref, p) for p in pinmap.PMOD_VCC), (plug.jumper, 1))
        add("GND", *((plug.ref, p) for p in pinmap.PMOD_GND))
        add("+3V3", (plug.jumper, 2))
    add("+3V3", *(("J1", p) for p in pinmap.HEADER_3V3), ("U1", 8), ("R1", 1), ("R2", 1), ("R3", 1), ("C1", 1))
    add("GND", *(("J1", p) for p in pinmap.HEADER_GND), ("U1", 1), ("U1", 2), ("U1", 3), ("U1", 4),
        ("C1", 2), ("JP4", 2))
    return nets


EXPECTED_PARTS = {
    "J1": ("40-pin header, 2x20 socket", "Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical"),
    "J2": ("In Pmod (ui_in)", "TinyTapeout:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER"),
    "J3": ("Out Pmod (uo_out)", "TinyTapeout:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER"),
    "J4": ("Bidir Pmod (uio)", "TinyTapeout:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER"),
    "JP1": ("VCC_IN to 3V3", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"),
    "JP2": ("VCC_OUT to 3V3", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"),
    "JP3": ("VCC_BIDIR to 3V3", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"),
    "JP4": ("WP to GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"),
    "TP1": ("WP", "TestPoint:TestPoint_Pad_D1.5mm"),
    "U1": ("CAT24C32", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"),
    "R1": ("3.9k", "Resistor_SMD:R_0603_1608Metric"),
    "R2": ("3.9k", "Resistor_SMD:R_0603_1608Metric"),
    "R3": ("1k", "Resistor_SMD:R_0603_1608Metric"),
    "C1": ("100n", "Capacitor_SMD:C_0603_1608Metric"),
    "H1": ("M2.5", f"{NAME}:MountingHole_2.75mm_M2.5_Land6.2"),
    "H2": ("M2.5", f"{NAME}:MountingHole_2.75mm_M2.5_Land6.2"),
}


def read_netlist(path: Path):
    doc = sexp.parse(path.read_text())
    nets = {}
    for net in find_all(find(doc, "nets"), "net"):
        name = str(find(net, "name")[1]).removeprefix("/")
        nets[name] = {(str(find(n, "ref")[1]), str(find(n, "pin")[1])) for n in find_all(net, "node")}
    parts = {}
    for comp in find_all(find(doc, "components"), "comp"):
        ref = str(find(comp, "ref")[1])
        fp = find(comp, "footprint")
        parts[ref] = (str(find(comp, "value")[1]), str(fp[1]) if fp else "")
    return nets, parts


def main(path: Path) -> int:
    nets, parts = read_netlist(path)
    want = expected_nets()
    errors = []
    for name, nodes in sorted(want.items()):
        got = nets.get(name)
        if got is None:
            errors.append(f"net {name}: missing")
        elif got != nodes:
            errors.append(f"net {name}: has {sorted(got - nodes)} extra, {sorted(nodes - got)} missing")
    for name, nodes in sorted(nets.items()):
        if name not in want and not name.startswith("unconnected-"):
            errors.append(f"net {name}: unexpected, with {sorted(nodes)}")
    stray = sorted(n for n in nets if n.startswith("unconnected-") and not n.startswith("unconnected-(J1-"))
    if stray:
        errors.append(f"unconnected pins off the Pi header: {stray}")
    for ref, (value, fp) in sorted(EXPECTED_PARTS.items()):
        if ref not in parts:
            errors.append(f"{ref}: missing")
        elif parts[ref] != (value, fp):
            errors.append(f"{ref}: value/footprint {parts[ref]}, want {(value, fp)}")
    for ref in sorted(set(parts) - set(EXPECTED_PARTS)):
        errors.append(f"{ref}: unexpected part {parts[ref]}")
    for e in errors:
        print("FAIL", e)
    print(f"{len(want)} nets and {len(EXPECTED_PARTS)} parts checked: "
          + ("OK" if not errors else f"{len(errors)} problems"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("tmp/netlist.net")))
