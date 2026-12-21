#!/usr/bin/env python3
"""Write rpi-pmod-adapter.kicad_sch from scripts/pinmap.py.

One sheet: the Raspberry Pi's 40-pin header in the middle, the three Pmod
plugs down the right with a 2-pin jumper each between the plug's VCC pins
and the Pi's 3V3 rail, and the HAT ID EEPROM with its pull-ups, decoupling,
write-protect test point and jumper along the bottom, each in a titled
box on an A4 sheet.  Every signal is a net label on
a short stub from its pin, so the connections are the pin map's and nothing
else; the Pi's 5V pins and GPIO 2 and 3 carry no-connect flags.

The symbols come from KiCad 10's own libraries (the Docker image's
/usr/share/kicad/symbols, or --kicad-symbols) and the Tiny Tapeout library
submodule, copied into the file's lib_symbols so it opens anywhere.  Every
uuid is uuid5 of a fixed namespace and the item's name, so a rerun writes
the same bytes.

Run: scripts/kicad10.sh schematic
"""

from __future__ import annotations

import argparse
import copy
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import pinmap
import sexp
from sexp import Sym as S
from sexp import find, find_all

ROOT = Path(__file__).resolve().parent.parent
NAME = "rpi-pmod-adapter"
TITLE = "RPi Pmod adapter"
DATE = "2026-12-21"
REV = "v0"
COMPANY = "mithro/rpi-pmod-adapter"
NAMESPACE = uuid.UUID("5e1b7d0c-2b7a-4c44-9c6e-7a1a2f3b4c5d")

TT_SYMBOLS = ROOT / "tinytapeout-kicad-libs/symbols/TinyTapeout.kicad_sym"

#: Footprints for the parts.
FP_HEADER = "Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical"
FP_PLUG = "TinyTapeout:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER"
FP_JUMPER = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
FP_EEPROM = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
FP_R = "Resistor_SMD:R_0603_1608Metric"
FP_C = "Capacitor_SMD:C_0603_1608Metric"
FP_HOLE = f"{NAME}:MountingHole_2.75mm_M2.5_Land6.2"
FP_TP = "TestPoint:TestPoint_Pad_D1.5mm"

STUB = 5.08       # a signal stub from a pin to its label
STUB_VCC = 10.16  # the Pi's 3V3 stub, past the 5V no-connect beside it
STUB_GND = 20.32  # a plug's GND stubs, past the labels of the rows beside them
VCC_DROP = 10.16  # a plug's VCC run drops this far, under the plug and its GND symbol
FONT = [S("font"), [S("size"), 1.27, 1.27]]


def uid(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, key))


def mm(v: float) -> float:
    return round(v, 4)


# --- library symbols -------------------------------------------------------

class Libs:
    """Symbol definitions pulled out of the .kicad_sym files by name."""

    def __init__(self, kicad_symbols: Path):
        self.paths = {"TinyTapeout": TT_SYMBOLS}
        self.kicad_symbols = kicad_symbols
        self.texts: dict[str, str] = {}

    def _text(self, lib: str) -> str:
        if lib not in self.texts:
            path = self.paths.get(lib, self.kicad_symbols / f"{lib}.kicad_sym")
            self.texts[lib] = path.read_text()
        return self.texts[lib]

    def _block(self, lib: str, name: str) -> sexp.Node:
        text = self._text(lib)
        key = f'\n\t(symbol "{name}"'
        i = text.find(key)
        if i < 0:
            raise SystemExit(f"{lib}:{name} not in {self.paths.get(lib, lib)}")
        j = text.find('\n\t(symbol "', i + 1)
        if j < 0:
            j = text.rfind("\n)")
        return sexp.parse(text[i + 1:j])

    def symbol(self, lib: str, name: str) -> sexp.Node:
        """``lib:name`` as a lib_symbols entry: renamed, and a derived symbol
        flattened onto its parent so the file stands alone."""
        node = self._block(lib, name)
        while ext := find(node, "extends"):
            parent = self._block(lib, ext[1])
            merged = copy.deepcopy(parent)
            own = {p[1]: p for p in find_all(node, "property")}
            for i, x in enumerate(merged):
                if isinstance(x, list) and x and x[0] == S("property") and x[1] in own:
                    merged[i] = own.pop(x[1])
            merged.extend(own.values())
            for unit in find_all(merged, "symbol"):
                unit[1] = name + unit[1][len(ext[1]):]
            node = merged  # its own "extends", if any, is checked next
        node[1] = f"{lib}:{name}"
        return node


def pins_of(symbol: sexp.Node) -> list[tuple[str, str, float, float]]:
    """(number, name, x, y) of each pin, library coordinates (y up)."""
    out = []
    for unit in find_all(symbol, "symbol"):
        for pin in find_all(unit, "pin"):
            at = find(pin, "at")
            out.append((str(find(pin, "number")[1]), str(find(pin, "name")[1]),
                        float(at[1]), float(at[2])))
    return out


# --- the sheet -------------------------------------------------------------

class Sheet:
    def __init__(self, libs: Libs):
        self.libs = libs
        self.lib_symbols: dict[str, sexp.Node] = {}
        self.items: list[sexp.Node] = []
        self.pwr = 0
        self.root = uid("sheet/root")

    # library symbols
    def lib(self, lib: str, name: str) -> sexp.Node:
        key = f"{lib}:{name}"
        if key not in self.lib_symbols:
            self.lib_symbols[key] = self.libs.symbol(lib, name)
        return self.lib_symbols[key]

    # primitives
    def wire(self, a, b, key: str) -> None:
        self.items.append([S("wire"), [S("pts"), [S("xy"), mm(a[0]), mm(a[1])], [S("xy"), mm(b[0]), mm(b[1])]],
                           [S("stroke"), [S("width"), 0], [S("type"), S("default")]],
                           [S("uuid"), uid("wire/" + key)]])

    def junction(self, p, key: str) -> None:
        self.items.append([S("junction"), [S("at"), mm(p[0]), mm(p[1])], [S("diameter"), 0],
                           [S("color"), 0, 0, 0, 0], [S("uuid"), uid("junction/" + key)]])

    def no_connect(self, p, key: str) -> None:
        self.items.append([S("no_connect"), [S("at"), mm(p[0]), mm(p[1])], [S("uuid"), uid("nc/" + key)]])

    def label(self, text: str, p, rot: int, key: str) -> None:
        justify = {0: ["left", "bottom"], 180: ["right", "bottom"]}[rot]
        self.items.append([S("label"), text, [S("at"), mm(p[0]), mm(p[1]), rot],
                           [S("effects"), FONT, [S("justify"), S(justify[0]), S(justify[1])]],
                           [S("uuid"), uid("label/" + key)]])

    def box(self, bounds, title: str, key: str) -> None:
        """A dashed rectangle round a section of the sheet, titled in its
        top-left corner.  Graphics only: it connects nothing."""
        x0, y0, x1, y1 = bounds
        self.items.append([S("rectangle"), [S("start"), mm(x0), mm(y0)], [S("end"), mm(x1), mm(y1)],
                           [S("stroke"), [S("width"), 0.15], [S("type"), S("dash")]],
                           [S("fill"), [S("type"), S("none")]], [S("uuid"), uid("box/" + key)]])
        self.items.append([S("text"), title, [S("exclude_from_sim"), S("no")], [S("at"), mm(x0 + 2.54), mm(y0 + 1.27), 0],
                           [S("effects"), [S("font"), [S("size"), 2.0, 2.0], [S("bold"), S("yes")]],
                            [S("justify"), S("left"), S("top")]],
                           [S("uuid"), uid("boxtitle/" + key)]])

    def text(self, text: str, p, key: str) -> None:
        self.items.append([S("text"), text, [S("exclude_from_sim"), S("no")], [S("at"), mm(p[0]), mm(p[1]), 0],
                           [S("effects"), FONT, [S("justify"), S("left"), S("bottom")]],
                           [S("uuid"), uid("text/" + key)]])

    # symbols
    def symbol(self, ref: str, lib: str, name: str, at, rot: int = 0, *, value: str,
               footprint: str = "", datasheet: str = "", description: str | None = None,
               in_bom: bool = True, hide_ref: bool = False, hide_value: bool = False,
               prop_at: dict[str, tuple] | None = None) -> dict[str, tuple[float, float]]:
        """Place ``lib:name`` with its origin at ``at``; returns each pin's
        sheet position by pin number.  ``prop_at`` moves a property's text,
        in library coordinates (y up) relative to the origin, with an
        optional third element, the text's rotation."""
        prop_at = prop_at or {}
        lsym = self.lib(lib, name)
        if rot and any((x, y) != (0.0, 0.0) for _, _, x, y in pins_of(lsym)):
            raise ValueError(f"{ref}: only a symbol whose pins sit at its origin may be rotated")
        lprops = {p[1]: p for p in find_all(lsym, "property")}
        if description is None:
            description = str(lprops["Description"][2]) if "Description" in lprops else ""
        sx, sy = at

        def prop(pname: str, pvalue: str, hide: bool) -> sexp.Node:
            lat = find(lprops[pname], "at") if pname in lprops else [None, 0, 0, 0]
            px, py, prot = float(lat[1]), float(lat[2]), int(lat[3])
            if pname in prop_at:
                px, py, *rest = prop_at[pname]
                prot = rest[0] if rest else prot
            if rot == 180:  # the text follows the symbol to its other side
                px, py = -px, -py
            node = [S("property"), pname, pvalue, [S("at"), mm(sx + px), mm(sy - py), prot]]
            if hide:
                node.append([S("hide"), S("yes")])
            eff = [S("effects"), FONT]
            ljust = find(find(lprops[pname], "effects") or [], "justify") if pname in lprops else None
            if pname in prop_at:  # moved text reads from its anchor outwards
                ljust = [S("justify"), S("left")]
            if ljust and not hide:
                eff.append(ljust)
            node.append(eff)
            return node

        node = [S("symbol"), [S("lib_id"), f"{lib}:{name}"], [S("at"), mm(sx), mm(sy), rot], [S("unit"), 1],
                [S("body_style"), 1], [S("exclude_from_sim"), S("no")], [S("in_bom"), S("yes" if in_bom else "no")],
                [S("on_board"), S("yes")], [S("in_pos_files"), S("yes")], [S("dnp"), S("no")],
                [S("uuid"), uid("symbol/" + ref)],
                prop("Reference", ref, hide_ref), prop("Value", value, hide_value),
                prop("Footprint", footprint, True), prop("Datasheet", datasheet, True),
                prop("Description", description, True)]
        pins = pins_of(lsym)
        for number, _, _, _ in pins:
            node.append([S("pin"), number, [S("uuid"), uid(f"pin/{ref}/{number}")]])
        node.append([S("instances"), [S("project"), NAME, [S("path"), "/" + self.root,
                                                             [S("reference"), ref], [S("unit"), 1]]]])
        self.items.append(node)
        return {number: (mm(sx + x), mm(sy - y)) for number, _, x, y in pins}

    def power(self, net: str, p, rot: int = 0) -> None:
        self.pwr += 1
        self.symbol(f"#PWR{self.pwr:02d}", "power", net, p, rot, value=net, hide_ref=True)

    def power_flag(self, p, key: str) -> None:
        """A PWR_FLAG: tells ERC this net is powered, when its source is
        behind a jumper rather than a power-output pin."""
        self.symbol(f"#FLG{key}", "power", "PWR_FLAG", p, 0, value="PWR_FLAG", hide_ref=True)

    # the stub-and-label idiom
    def stub(self, p, side: str, net: str, key: str, length: float = STUB) -> tuple[float, float]:
        """A wire from pin ``p`` outwards on ``side`` ("L" or "R") ending in
        a label ``net``; returns the far end."""
        end = (p[0] - length, p[1]) if side == "L" else (p[0] + length, p[1])
        self.wire(p, end, key)
        self.label(net, end, 180 if side == "L" else 0, key)
        return end

    # file
    def dump(self) -> str:
        lib_symbols = [S("lib_symbols")] + [self.lib_symbols[k] for k in sorted(self.lib_symbols)]
        doc = [S("kicad_sch"), [S("version"), 20260306], [S("generator"), "eeschema"],
               [S("generator_version"), "10.0"], [S("uuid"), self.root], [S("paper"), PAPER],
               [S("title_block"), [S("title"), TITLE], [S("date"), DATE], [S("rev"), REV], [S("company"), COMPANY],
                [S("comment"), 1, "Generated by scripts/make_schematic.py from scripts/pinmap.py"],
                [S("comment"), 2, "Raspberry Pi HAT: three Pmod plugs for emulating Tiny Tapeout peripherals"]],
               lib_symbols] + self.items + [
               [S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]],
               [S("embedded_fonts"), S("no")]]
        return sexp.dump(doc) + "\n"


# --- the design ------------------------------------------------------------

#: Sheet positions, as counts of KiCad's 1.27 mm connection grid (y down):
#: every pin, wire end and label has to land on it or ERC flags it.
G = 1.27


def grid(x: int, y: int) -> tuple[float, float]:
    return (mm(x * G), mm(y * G))


#: A4 landscape, 297 x 210 mm.  The frame's inner edge is about 12 mm in
#: and KiCad's title block fills x > 177, y > 165, so each section sits in
#: a titled box clear of both.
PAPER = "A4"
PI_AT = grid(60, 42)
PI_BOX = (14.0, 14.0, 142.0, 122.0)
PLUG_X, PLUG_Y = 172 * G, (24 * G, 52 * G, 80 * G)
JUMPER_X = PLUG_X + 42 * G
PLUG_BOX = (182.0, 14.0, 284.0, 122.0)
EEPROM_AT = grid(46, 125)
CAP_AT = grid(72, 125)
PULLUP_X, PULLUP_Y = (84 * G, 96 * G, 108 * G), 125 * G
WP_JUMPER_AT = grid(128, 127)
EEPROM_BOX = (14.0, 128.0, 176.0, 194.0)
HOLES_AT = (grid(190, 112), grid(200, 112))
HOLES_BOX = (182.0, 128.0, 284.0, 158.0)


def pi_header(sh: Sheet) -> None:
    sh.box(PI_BOX, "Raspberry Pi 40-pin header", "pi")
    nets = pinmap.gpio_nets()
    header_gpio = {pin: g for g, pin in pinmap.HEADER_PIN.items()}
    pins = sh.symbol("J1", "Connector", "Raspberry_Pi_4", PI_AT, value="40-pin header, 2x20 socket",
                     footprint=FP_HEADER, description="Raspberry Pi 40-pin GPIO header, seen from the Pi",
                     prop_at={"Reference": (-30.48, 27.94)})
    sx = PI_AT[0]
    for number, p in pins.items():
        pin = int(number)
        if pin in header_gpio:
            g = header_gpio[pin]
            side = "L" if p[0] < sx else "R"
            if g in pinmap.OPEN:
                sh.no_connect(p, f"J1/{pin}")
            else:
                sh.stub(p, side, nets[g], f"J1/{pin}")
        elif pin in pinmap.HEADER_5V:
            if pin == pinmap.HEADER_5V[0]:
                sh.no_connect(p, "J1/5V")
        elif pin in pinmap.HEADER_3V3:
            if pin == pinmap.HEADER_3V3[0]:
                end = (p[0] + STUB_VCC, p[1])
                sh.wire(p, end, "J1/3V3")
                sh.power("+3V3", end)
        elif pin in pinmap.HEADER_GND:
            if pin == pinmap.HEADER_GND[0]:
                sh.power("GND", p)
        else:
            raise SystemExit(f"header pin {pin} unplaced")
    sh.text("5V: not connected.  GPIO 2 and 3: open.  Every other GPIO goes to one Pmod pin.",
            (PI_BOX[0] + 2.54, PI_BOX[3] - 2.54), "pi-note")


def plugs(sh: Sheet) -> None:
    sh.box(PLUG_BOX, "Pmod plugs", "plugs")
    for plug, py in zip(pinmap.PLUGS, PLUG_Y):
        pins = sh.symbol(plug.ref, "TinyTapeout", "PMOD_PERIPH_2x6", (PLUG_X, py),
                         value=f"{plug.name} ({plug.bank})", footprint=FP_PLUG,
                         description="2x6 right-angle Pmod plug, drawn for the underside")
        for bit, pin in enumerate(pinmap.PMOD_PIN):
            side = "L" if pin <= 6 else "R"
            sh.stub(pins[str(pin)], side, plug.bit_net(bit), f"{plug.ref}/{pin}")
        # GND: a long stub past the labels, then the symbol hanging down.
        for pin in pinmap.PMOD_GND:
            p = pins[str(pin)]
            side = "L" if pin <= 6 else "R"
            end = (p[0] - STUB_GND, p[1]) if side == "L" else (p[0] + STUB_GND, p[1])
            sh.wire(p, end, f"{plug.ref}/{pin}")
            sh.power("GND", end)
        # VCC: the left pin gets a label; the right pin drops below the
        # plug, clear of the GND symbol, and runs to the jumper, whose
        # other side is 3V3.
        left, right = pins[str(pinmap.PMOD_VCC[0])], pins[str(pinmap.PMOD_VCC[1])]
        sh.stub(left, "L", plug.vcc_net, f"{plug.ref}/{pinmap.PMOD_VCC[0]}")
        corner = (right[0] + STUB, right[1] + VCC_DROP)
        sh.wire(right, (corner[0], right[1]), f"{plug.ref}/{pinmap.PMOD_VCC[1]}")
        sh.wire((corner[0], right[1]), corner, f"{plug.ref}/vcc-drop")
        jp = sh.symbol(plug.jumper, "Jumper", "Jumper_2_Open", (JUMPER_X, corner[1]),
                       value=f"{plug.vcc_net} to 3V3", footprint=FP_JUMPER,
                       description="2-pin header; fit the shunt to feed the plug's VCC from the Pi's 3V3")
        # A pin only joins a wire at the wire's end, so the run to the
        # jumper is two wires meeting at the PWR_FLAG.
        flag = (corner[0] + 3 * STUB_VCC, corner[1])
        sh.wire(corner, flag, f"{plug.ref}/vcc-run")
        sh.wire(flag, jp["1"], f"{plug.jumper}/1")
        sh.junction(flag, f"{plug.jumper}/flag")
        sh.label(plug.vcc_net, (corner[0] + STUB, corner[1]), 0, f"{plug.ref}/vcc")
        sh.power_flag(flag, plug.jumper[2:])
        end = (jp["2"][0] + 2.54, jp["2"][1])
        sh.wire(jp["2"], end, f"{plug.jumper}/2")
        sh.power("+3V3", end)
    sh.text("A plug's VCC pins reach the Pi's 3V3 only through the jumper beside it: open by default.",
            (PLUG_BOX[0] + 2.54, PLUG_BOX[3] - 2.54), "vcc-note")


def eeprom(sh: Sheet) -> None:
    sh.box(EEPROM_BOX, "HAT ID EEPROM", "eeprom")
    u = sh.symbol("U1", "Memory_EEPROM", "24LC32", EEPROM_AT, value="CAT24C32",
                  footprint=FP_EEPROM, datasheet="https://www.onsemi.com/pdf/datasheet/cat24c32-d.pdf",
                  description="HAT ID EEPROM: 32 kbit I2C, 16-bit addressed, at 0x50")
    # A0..A2 to a GND bus on the left.
    bus_x = u["1"][0] - STUB
    for number in ("1", "2", "3"):
        sh.wire(u[number], (bus_x, u[number][1]), f"U1/{number}")
    bottom = (bus_x, u["4"][1])
    sh.wire((bus_x, u["1"][1]), bottom, "U1/abus")
    sh.wire(bottom, u["4"], "U1/abus-gnd")
    for number in ("2", "3"):
        sh.junction((bus_x, u[number][1]), f"U1/{number}")
    sh.power("GND", u["4"])
    top = (u["8"][0], u["8"][1] - STUB)
    sh.wire(u["8"], top, "U1/8")
    sh.power("+3V3", top)
    for number, net in (("5", "ID_SD"), ("6", "ID_SC"), ("7", "WP")):
        sh.stub(u[number], "R", net, f"U1/{number}")
    # Pull-ups: 3.9k on the ID lines and 1k on WP, the HAT design guide's
    # values (the CAT24C32 pulls WP down inside, hence the stiff 1k).
    for ref, x, net, value in zip(("R1", "R2", "R3"), PULLUP_X, ("ID_SD", "ID_SC", "WP"), ("3.9k", "3.9k", "1k")):
        r = sh.symbol(ref, "Device", "R", (x, PULLUP_Y), value=value, footprint=FP_R,
                      prop_at={"Reference": (2.54, 1.27, 0), "Value": (2.54, -1.27, 0)})
        sh.power("+3V3", r["1"])
        corner = (r["2"][0], r["2"][1] + 2.54)
        sh.wire(r["2"], corner, f"{ref}/2")
        sh.stub(corner, "R", net, f"{ref}/label")
    c = sh.symbol("C1", "Device", "C", CAP_AT, value="100n", footprint=FP_C)
    sh.power("+3V3", c["1"])
    sh.power("GND", c["2"])
    # Write protect, as the design guide draws it: WP on a test point for
    # the factory, and a jumper to short it to GND for rewriting.
    jp = sh.symbol("JP4", "Jumper", "Jumper_2_Open", WP_JUMPER_AT, value="WP to GND", footprint=FP_JUMPER,
                   description="2-pin header; fit the shunt to ground WP and allow writing the ID EEPROM")
    tp = (jp["1"][0] - STUB, jp["1"][1])
    sh.wire(jp["1"], tp, "JP4/1")
    sh.symbol("TP1", "Connector", "TestPoint", tp, value="WP", footprint=FP_TP, hide_value=True, in_bom=False,
              description="Test point on the ID EEPROM's write protect pin")
    sh.stub(tp, "L", "WP", "TP1/1")
    sh.junction(tp, "TP1/junction")  # the jumper's wire, the stub and the pin meet
    corner = (jp["2"][0] + STUB, jp["2"][1])
    sh.wire(jp["2"], corner, "JP4/2")
    end = (corner[0], corner[1] + 2.54)
    sh.wire(corner, end, "JP4/gnd-drop")
    sh.power("GND", end)
    sh.text("ID_SD / ID_SC are GPIO 0 / 1; the EEPROM answers at 0x50.  WP is held high (write protected): "
            "fit JP4 to write it.", (EEPROM_BOX[0] + 2.54, EEPROM_BOX[3] - 2.54), "eeprom-note")


def holes(sh: Sheet) -> None:
    sh.box(HOLES_BOX, "Mounting", "holes")
    for ref, at in zip(("H1", "H2"), HOLES_AT):
        sh.symbol(ref, "Mechanical", "MountingHole", at, value="M2.5", footprint=FP_HOLE, in_bom=False)


def build(kicad_symbols: Path) -> str:
    sh = Sheet(Libs(kicad_symbols))
    pi_header(sh)
    plugs(sh)
    eeprom(sh)
    holes(sh)
    return sh.dump()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kicad-symbols", type=Path, default=Path("/usr/share/kicad/symbols"),
                    help="KiCad's symbol library directory")
    ap.add_argument("--out", type=Path, default=ROOT / f"{NAME}.kicad_sch")
    args = ap.parse_args()
    args.out.write_text(build(args.kicad_symbols))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
