# RPi Pmod adapter

A board that sits on a Raspberry Pi's 40-pin header and presents three Pmod
plugs, so the Pi can emulate the Pmod devices a Tiny Tapeout design talks to.

- [Pin map](docs/pin-map.md): the 40-pin header, the three Pmod connectors,
  and one table per emulated device.
- [Schematic](rpi-pmod-adapter.kicad_sch) (KiCad 10), drawn by
  `scripts/make_schematic.py` from the pin map in `scripts/pinmap.py`:
  the header, the three plugs with a jumper each between the plug's VCC and
  the Pi's 3V3, and the HAT ID EEPROM.

![The schematic](images/schematic.svg)

## Working on it

The schematic is generated, so change `scripts/pinmap.py` or
`scripts/make_schematic.py` rather than the `.kicad_sch`.  KiCad 10 runs
from its Docker image, through `scripts/kicad10.sh`:

```sh
scripts/kicad10.sh schematic   # rewrite rpi-pmod-adapter.kicad_sch
scripts/kicad10.sh check       # ERC, then the netlist against the pin map
scripts/kicad10.sh images      # images/schematic.svg
```

The Tiny Tapeout Pmod symbol and footprint come from the
`tinytapeout-kicad-libs` submodule: `git submodule update --init` after
cloning.

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
