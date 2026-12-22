# RPi Pmod adapter

A board that sits on a Raspberry Pi's 40-pin header and presents three Pmod
plugs, so the Pi can emulate the Pmod devices a Tiny Tapeout design talks to.

- [Pin map](docs/pin-map.md): the 40-pin header, the three Pmod connectors,
  and one table per emulated device.
- [Schematic](rpi-pmod-adapter.kicad_sch) (KiCad 10), drawn by
  `scripts/make_schematic.py` from the pin map in `scripts/pinmap.py`:
  the header, the three plugs with a jumper each between the plug's VCC and
  the Pi's 3V3, and the HAT ID EEPROM.  The header is the project's own
  symbol (`rpi-pmod-adapter.kicad_sym`, written by the same script), drawn
  as the Pi's pinout draws it: pin 1 top left, odd pins down the left, even
  down the right, every one of the 40 named as raspberrypi.com names it and
  wired or flagged.

![The schematic](images/schematic.svg)

- [Board](rpi-pmod-adapter.kicad_pcb), placed by `scripts/make_pcb.py` from
  the schematic's netlist: a Pi HAT's 65 mm rounded rectangle, the 2x20
  socket under the board onto the Pi along one long edge, the three Pmod
  plugs under the other, a VCC jumper standing on each plug's VCC side,
  the ID EEPROM and its pull-ups on the back just below the socket's
  body, its write-protect jumper on the front under the socket's ID_SD
  and ID_SC pins.  The front silk names every hole and pad
  (`scripts/labels.py`): under the socket, two bands of upright text, the
  nearer for the even pins and the farther for the odd, each the Tiny
  Tapeout signal the pin carries ("ui0") or the rail; at each plug, the
  Pi's GPIO ("G16") below the pin 1-6 row and above the 7-12 row, and
  the plug's Tiny Tapeout name above.  Every rail label is marked out:
  GND knocked out of a solid block, VCC, 3V3 and 5V in a box.  The
  front also carries the version, KiCad's text variable `GIT_DESCRIBE`,
  which `scripts/kicad10.sh` resolves in every export of the board (DRC,
  the renders; `-D GIT_DESCRIBE=...` to kicad-cli) from
  `scripts/describe.py`: `git describe --tags --always`, `-dirty` when a
  tracked file outside `images/` is modified, so the board file never
  changes with the commit it is committed in and a render shows the
  commit its board is at; in the KiCad GUI set it under Board Setup,
  Text Variables.  The plugs hang under the board, so
  the row nearest the plug edge is the upper one at the host, where
  Digilent's Pmod specification puts pins 1 to 6, and its figures 2 and
  5 put pin 1 at the left end seen from above, VCC at the right; the
  plug footprint is the project's own renumbering of Tiny Tapeout's
  under-board plug, whose pin 1 is on the inner row at the right end
  (`rpi-pmod-adapter.pretty`).  The plugs are 22.86 mm apart, the
  0.9 in the specification sets between host ports along a board edge
  and between a module's plugs, which is where the demoboard's and the
  Arty's hosts are and where Pat Deegan's board has its plugs;
  `check_pcb.py` measures that on the pads.
- Routed by `scripts/route_pcb.py` on a 1.27 mm grid over the two copper
  layers, every through-hole pad on the grid and the SMD pads within a
  short stub of it: a negotiated-congestion maze router (each net by
  Dijkstra, over and over with the others in place, a cell two nets want
  priced higher each round) gives a nearly legal routing; OR-tools'
  CP-SAT re-solves a patch of the board around each cell still shared,
  with the rest fixed, until none is; then it keeps re-solving random
  patches, keeping each result that is no worse, to cut vias, crossings
  (a cell carrying one net per layer) and copper length, in that order
  of weight.  The Pi joins its own header pins of a net (its GND pins,
  its 3V3 pins), so the board routes every other pad to some socket pin
  and never one socket pin to another.  The result, `routes.json`, is
  85 tracks and 21 vias for the 32 nets, which `make_pcb.py` lays onto
  the board as `scripts/copper.py` sizes them: every corner cut to two
  45-degree bends (a staircase of single steps becomes one diagonal),
  0.8 mm vias on a 0.4 mm drill, the signals 0.25 mm wide and the power
  nets (GND, 3V3, each plug's VCC) 0.6 mm, necked to 0.38 mm where a
  segment passes a 1.7 mm pad of another net (the most the 0.2 mm
  clearance leaves beside one on the 1.27 mm grid), each segment's
  width decided from the pads around it by the generator and the
  checker alike.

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
scripts/kicad10.sh pcb         # rewrite rpi-pmod-adapter.kicad_pcb from the netlist and routes.json
scripts/kicad10.sh route       # rewrite routes.json from the board's pads, then the board
scripts/kicad10.sh pcb-check   # DRC with schematic parity, then the board against its spec
scripts/kicad10.sh pcb-images  # images/pcb-*.png
scripts/kicad10.sh assembly    # images/assembly-*.png, on a simplified Pi and Arty
```

The Tiny Tapeout Pmod symbol and footprint come from the
`tinytapeout-kicad-libs` submodule: `git submodule update --init` after
cloning.

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
