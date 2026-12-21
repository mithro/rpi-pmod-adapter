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

- [Board](rpi-pmod-adapter.kicad_pcb), placed by `scripts/make_pcb.py` from
  the schematic's netlist on the Raspmod THT outline: the 2x20 socket under
  the board onto the Pi, the three Pmod plugs under the far edge, the ID
  EEPROM on the tab beside pin 40, a VCC jumper beside each plug.  Not yet
  routed.

![The board from above](images/pcb-top.png)
![The board from below](images/pcb-bottom.png)
![The board, isometric](images/pcb-iso.png)
![The board side-on](images/pcb-side.png)

## Working on it

The schematic and the board are generated, so change `scripts/pinmap.py`,
`scripts/make_schematic.py` or `scripts/make_pcb.py` rather than the
`.kicad_sch` or `.kicad_pcb`.  KiCad 10 runs
from its Docker image, through `scripts/kicad10.sh`:

```sh
scripts/kicad10.sh schematic   # rewrite rpi-pmod-adapter.kicad_sch
scripts/kicad10.sh check       # ERC, then the netlist against the pin map
scripts/kicad10.sh images      # images/schematic.svg
scripts/kicad10.sh pcb         # rewrite rpi-pmod-adapter.kicad_pcb from the netlist
scripts/kicad10.sh pcb-check   # DRC with schematic parity, then the board against its spec
scripts/kicad10.sh pcb-images  # images/pcb-*.png
```

The Tiny Tapeout Pmod symbol and footprint come from the
`tinytapeout-kicad-libs` submodule: `git submodule update --init` after
cloning.

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
