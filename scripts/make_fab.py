#!/usr/bin/env python3
"""The parts list and the placement list a board house's assembly
service asks for, from the board file: bom.csv and positions.csv.

    scripts/kicad10.sh gerbers        (runs this after the Gerbers)

Every part is named as the generic part it is (a pin socket, a pin
header, a resistor of a value and size), not by the name its footprint
or symbol has in this project: any maker's 2.54 mm part of that shape
fits.  Every part is fitted on the bottom of the board, and the script
fails if one is not: a footprint must be flipped onto the back, or be
the plug's, which is drawn from the front with its body under the board.

A part marked do-not-populate in the schematic (the jumpers: fit one
by hand where it is wanted) is in bom.csv with "no (DNP)" under
Populate, and not in positions.csv.

positions.csv gives each part's place in mm from the board's
bottom-left corner as seen from the top (x to the right, y up): pin 1
of a through-hole part (its pad "1", wherever the footprint's own
origin is) and the centre of a surface-mount part, with the angle
KiCad holds for the footprint.

Runs under KiCad's own Python (pcbnew).
"""
import argparse
import csv
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
#: Footprint to (description, package), in the words of a distributor's
#: catalogue.  The value is added for the parts that have one.
GENERIC = {
    "Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical":
        ("Pin socket, 2x20, 2.54 mm pitch, vertical, through-hole", "2x20 P2.54mm"),
    "rpi-pmod-adapter:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER_HostNumbered":
        ("Pin header, 2x06, 2.54 mm pitch, right-angle, through-hole", "2x06 P2.54mm"),
    "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical":
        ("Pin header, 1x02, 2.54 mm pitch, vertical, through-hole", "1x02 P2.54mm"),
    "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm": ("I2C EEPROM, 32 kbit", "SOIC-8"),
    "Resistor_SMD:R_0603_1608Metric": ("Resistor", "0603"),
}
#: Parts whose value says which part to buy; a connector's value in the
#: schematic is what it is for on this board, which a buyer does not need.
VALUED = ("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "Resistor_SMD:R_0603_1608Metric")
#: Drawn from the front, fitted under the board.
UNDER = ("rpi-pmod-adapter:PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER_HostNumbered",)


def ref_key(ref: str) -> tuple[str, int]:
    head = ref.rstrip("0123456789")
    return head, int(ref[len(head):] or 0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pcb", type=Path, default=ROOT / "rpi-pmod-adapter.kicad_pcb")
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/gerbers")
    args = ap.parse_args()
    board = pcbnew.LoadBoard(str(args.pcb))
    # The outline's own corner, not its drawn line's outer edge.
    edge = [q for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts for q in (d.GetStart(), d.GetEnd())]
    left, bottom = min(q.x for q in edge), max(q.y for q in edge)
    parts, on_top = [], []
    for fp in board.Footprints():
        if fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM:
            continue        # the mounting holes: nothing is fitted
        name = fp.GetFPIDAsString()
        if name not in GENERIC:
            sys.exit(f"{fp.GetReference()}: no generic description for footprint {name}")
        if not (fp.IsFlipped() or name in UNDER):
            on_top.append(fp.GetReference())
        pos = fp.GetPosition()
        if not fp.GetAttributes() & pcbnew.FP_SMD:
            (pos,) = [pad.GetPosition() for pad in fp.Pads() if pad.GetNumber() == "1"]
        parts.append({"ref": fp.GetReference(), "name": name, "value": fp.GetValue() if name in VALUED else "",
                      "fit": not fp.IsDNP(),
                      "x": pcbnew.ToMM(pos.x - left), "y": pcbnew.ToMM(bottom - pos.y),
                      "angle": fp.GetOrientationDegrees() % 360})
    if on_top:
        sys.exit(f"fitted on the top of the board: {', '.join(sorted(on_top, key=ref_key))}")
    parts.sort(key=lambda p: ref_key(p["ref"]))
    args.out.mkdir(parents=True, exist_ok=True)
    groups: dict[tuple[str, str, bool], list[str]] = {}
    for p in parts:
        groups.setdefault((p["name"], p["value"], p["fit"]), []).append(p["ref"])
    with (args.out / "bom.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Quantity", "Description", "Value", "Package", "Populate"])
        for (name, value, fit), refs in sorted(groups.items(), key=lambda g: ref_key(g[1][0])):
            w.writerow([",".join(refs), len(refs), GENERIC[name][0], value, GENERIC[name][1], "yes" if fit else "no (DNP)"])
    with (args.out / "positions.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "X (mm)", "Y (mm)", "Side", "Rotation"])
        placed = [p for p in parts if p["fit"]]
        for p in placed:
            w.writerow([p["ref"], f"{p['x']:.3f}", f"{p['y']:.3f}", "bottom", f"{p['angle']:g}"])
    print(f"wrote {args.out}/bom.csv ({len(groups)} lines) and positions.csv ({len(placed)} parts, all on the bottom; "
          f"{len(parts) - len(placed)} not populated)")


if __name__ == "__main__":
    main()
