#!/usr/bin/env python3
"""Check scripts/pinmap.py against docs/pin-map/index.html.

The page's HDR table (header pin -> GPIO or rail) and MAP table (GPIO ->
bank and bit) are the documented allocation; the schematic is drawn from
pinmap.py.  This ties the two together, so a slip in either shows up.

Run: scripts/kicad10.sh check   (or directly, with uv run --no-project
python -I scripts/check_pinmap_docs.py)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

import pinmap

PAGE = Path(__file__).resolve().parent.parent / "docs/pin-map/index.html"


def page_plugs(text: str) -> tuple[list[tuple[str, str]], list[int]]:
    """The page's plugs as (name, bank) in order, and its Pmod pin for each
    bank bit, from its pmodPin function."""
    plugs = re.findall(r'\{name:"([^"]+)",bank:"(\w+)"', text)
    lo, hi = re.search(r"function pmodPin\(bit\)\{ return bit<4 \? bit\+(\d+) : bit\+(\d+); \}", text).groups()
    return plugs, [bit + int(lo if bit < 4 else hi) for bit in range(8)]


def page_tables(text: str) -> tuple[dict[int, int | str], dict[int, tuple[str, int]]]:
    hdr_src = re.search(r"var HDR = \{(.*?)\};", text).group(1)
    hdr: dict[int, int | str] = {}
    for pin, value in re.findall(r'(\d+):("?[^,"]+"?)', hdr_src):
        hdr[int(pin)] = int(value) if value.isdigit() else value.strip('"')
    banks: dict[int, tuple[str, int]] = {}
    for g, bank, bit in re.findall(r'^\s*(\d+):\{type:"\w+", bank:"(\w+)", bit:(\d)', text, re.M):
        banks[int(g)] = (bank, int(bit))
    return hdr, banks


def main() -> int:
    text = PAGE.read_text()
    hdr, banks = page_tables(text)
    plugs, pmod_pin = page_plugs(text)
    errors = []
    if plugs != [(plug.name, plug.bank) for plug in pinmap.PLUGS]:
        errors.append(f"plugs: page {plugs}, pinmap {[(p.name, p.bank) for p in pinmap.PLUGS]}")
    if pmod_pin != list(pinmap.PMOD_PIN):
        errors.append(f"Pmod pin per bit: page {pmod_pin}, pinmap {list(pinmap.PMOD_PIN)}")
    want_hdr: dict[int, int | str] = {pin: g for g, pin in pinmap.HEADER_PIN.items()}
    want_hdr.update({p: "3V3" for p in pinmap.HEADER_3V3})
    want_hdr.update({p: "5V" for p in pinmap.HEADER_5V})
    want_hdr.update({p: "GND" for p in pinmap.HEADER_GND})
    for pin in range(1, 41):
        if hdr.get(pin) != want_hdr.get(pin):
            errors.append(f"header pin {pin}: page {hdr.get(pin)!r}, pinmap {want_hdr.get(pin)!r}")
    want_banks = {g: (plug.bank, bit) for plug in pinmap.PLUGS for bit, g in enumerate(plug.gpio)}
    for g in range(28):
        if banks.get(g) != want_banks.get(g):
            errors.append(f"GPIO{g}: page {banks.get(g)}, pinmap {want_banks.get(g)}")
    for e in errors:
        print("FAIL", e)
    print(f"40 header pins, 28 GPIOs, the plugs and the Pmod pin order checked against {PAGE.name}: " + ("OK" if not errors else f"{len(errors)} problems"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
