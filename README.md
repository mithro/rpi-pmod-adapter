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
  EEPROM on the tab beside pin 40, a VCC jumper beside each plug.  The
  front silk names every hole and pad (`scripts/labels.py`): under the
  socket, two bands of upright text, the nearer for the even pins and the
  farther for the odd, each the Tiny Tapeout signal and the BCM GPIO
  ("ui0 G16"); at each plug, the signal above the pin 1-6 row and below
  the 7-12 row.  Not yet routed.

![The board from above](images/pcb-top.png)
![The board from below](images/pcb-bottom.png)
![The board, isometric](images/pcb-iso.png)
![The board side-on](images/pcb-side.png)

Where it lives: on a Raspberry Pi's header, its plugs in three of an Arty
A7's four Pmod hosts.  The Pi and the Arty are simplified models
(`scripts/make_models.py`, from the makers' drawings as read by
[fpgas.online-mechanical](https://github.com/fpgas-online/fpgas.online-mechanical)):
outlines, holes, the headers and the parts that stand tallest.  The
adapter's underside is 11.04 mm above the Pi, the socket on the header's
body; the Arty's top face is 2.70 mm above the Pi's, where the plug rows
meet the host rows.

![The board on a Pi 4B and an Arty A7](images/assembly-iso.png)
![From above](images/assembly-top.png)
![Along the header from the pin-1 end: Pi, adapter, Arty](images/assembly-end.png)
![The plugs in the Arty's hosts](images/assembly-plugs.png)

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
scripts/kicad10.sh assembly    # images/assembly-*.png, on a simplified Pi and Arty
```

The Tiny Tapeout Pmod symbol and footprint come from the
`tinytapeout-kicad-libs` submodule: `git submodule update --init` after
cloning.

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
