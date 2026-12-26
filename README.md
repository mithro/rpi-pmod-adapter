# RPi Pmod adapter

A Raspberry Pi HAT that sits on the Pi's 40-pin header and presents three
Pmod plugs, one for each Tiny Tapeout bank, so the Pi can emulate the Pmod
peripherals a Tiny Tapeout design talks to.  It plugs sideways into a Tiny
Tapeout demoboard or a Digilent Arty A7: its plugs are 22.86 mm (0.9 in)
apart, the pitch the Pmod specification sets between a host's ports, so
three hosts in a row take all three plugs at once.

![The board from above](images/pcb-top.png)

![The board, isometric](images/pcb-iso.png)

- [How it works](#how-it-works): the plugs, the jumpers, the silk screen,
  the ID EEPROM and the pin map.
- [Getting one made](#getting-one-made): the parts, the board and the
  Gerbers.
- [For developers](#for-developers): the scripts that generate and check
  everything.

## How it works

- The Pi is the peripheral: it plays the Pmod devices a Tiny Tapeout
  design expects, so each plug carries one Tiny Tapeout bank, bit for bit.
- Bits 0 to 3 of a bank are on Pmod pins 1 to 4 and bits 4 to 7 on pins 7
  to 10; pins 5 and 11 are GND and pins 6 and 12 are VCC, as on every Pmod.
- Every GPIO from 4 to 27 carries one bit; GPIO 0 and 1 are the HAT ID
  EEPROM's bus and GPIO 2 and 3 are left open.
- The Pi's 5V pins are not connected; the board takes its 3V3 from the
  Pi's pins 1 and 17.

### The three plugs

| Plug | Silk title        | Tiny Tapeout bank | Demoboard host | Data flow             | Pmod pins 1-4 (bits 0-3) | Pmod pins 7-10 (bits 4-7) | VCC jumper |
|------|-------------------|-------------------|----------------|-----------------------|--------------------------|---------------------------|------------|
| J2   | `OUTPUT` `uo_out` | `uo_out[7:0]`     | `OUTPUT`       | chip drives, Pi reads | GPIO 5, 26, 16, 25       | GPIO 15, 21, 20, 19       | JP1        |
| J3   | `BIDIR` `uio`     | `uio[7:0]`        | `BIDIR`        | both ways             | GPIO 8, 10, 9, 11        | GPIO 13, 12, 6, 7         | JP2        |
| J4   | `INPUT` `ui_in`   | `ui_in[7:0]`      | `INPUT`        | Pi drives, chip reads | GPIO 24, 23, 18, 14      | GPIO 22, 27, 17, 4        | JP3        |

- The plugs are in the order of a Tiny Tapeout demoboard's hosts.  The
  boards meet edge to edge, half a turn apart, so J4 goes into the
  demoboard's leftmost host (`INPUT`) and J2 into its rightmost
  (`OUTPUT`); the demoboard v2.1.2 and v3.4 have the same order.

- The GPIOs are chosen so the Pi's hardware blocks land where they help:
  the SPI slave (BSC on the Pi 4, SPI4 on the Pi 5) on the QSPI flash and
  PSRAM signals, the two hardware UARTs on the Tiny Tapeout UART0 and
  UART1 signals, and each bank inside one PIO window on the Pi 5 (the
  In bank's OUT window is GPIO 14 to 27, with GPIO 4 its SET pin).
- [docs/pin-map.md](docs/pin-map.md) has the full tables: the header pin
  by pin, every Pmod pin, and one table per emulated device.

![The three Pmod connectors, pin by pin](docs/pin-map/pmod-connectors.svg)

### The jumpers

All four are 2-pin headers, open unless you fit a shunt.  Leave JP1 to
JP3 open unless you mean to tie a host's Pmod VCC to the Pi's 3V3, for a
host that does not power its own Pmod VCC pins; with two live supplies on
one rail, keep it open.

| Jumper | Where                                  | Fitted                                                | Open (no shunt)                                               |
|--------|----------------------------------------|-------------------------------------------------------|---------------------------------------------------------------|
| JP1    | Beside the Out plug, on its VCC side   | J2's VCC pins (6 and 12) are fed from the Pi's 3V3    | J2's VCC pins connect to nothing on this board                |
| JP2    | Beside the Bidir plug, on its VCC side | J3's VCC pins are fed from the Pi's 3V3               | J3's VCC pins connect to nothing on this board                |
| JP3    | Beside the In plug, on its VCC side    | J4's VCC pins are fed from the Pi's 3V3               | J4's VCC pins connect to nothing on this board                |
| JP4    | On the front, between the Out and Bidir plugs' titles       | WP is grounded, so the Pi can write the HAT ID EEPROM | WP is pulled up through R3, so the EEPROM is write-protected  |

- Each plug's VCC pins reach the Pi's 3V3 only through its own jumper, so
  a host's 3V3 and the Pi's never meet unless you fit the shunt.
- On each VCC jumper, the pin labelled `VCC`, the one further from the
  plug edge in line with the plug's pins 7 to 12, is the plug's VCC; the
  pin labelled `3V3`, nearest the plug edge, is the Pi's.

### The silk screen

- The front reads with the plug edge up, the way a Tiny Tapeout
  demoboard's silk reads when the plugs are in its hosts.
- Each plug is titled as the demoboard titles the host it goes into: the
  bank's name (`ui_in`), then `INPUT`, `BIDIR` or `OUTPUT` knocked out of
  a solid block at the demoboard's size, in the corner of a thin frame
  round the plug's labels.
- `G16` at a plug pad means Pi GPIO 16; the labels sit beside each row of
  pads, between the pads and the board's edge for pins 1 to 6 and
  between the pads and the title for pins 7 to 12.
- A solid bar behind each plug's two GND pads joins their `GND` labels,
  as the demoboard marks its hosts' GND pins.
- Under the socket are two bands of upright text, one per socket row:
  the nearer band names the even pins (2 to 40) and the farther the odd
  (1 to 39), as the legend at the end says.
- A socket label is the Tiny Tapeout signal the Pi's pin carries, `ui0`,
  `uo0` or `io0` for bit 0 of `ui_in`, `uo_out` or `uio`, or its rail;
  `nc` is a pin the board leaves open.
- Every `GND` label is knocked out of a solid block, and every `VCC`,
  `3V3` or `5V` label is boxed, so the rails stand out from the signals.
- The version on the front is the output of `git describe` for the commit
  the board was exported from; `-dirty` on the end means a tracked file
  other than a render was modified at export (`scripts/describe.py`).
- On the back, the `ID EEPROM` label marks the EEPROM cluster, with the
  board's title to its right; each plug's outline has its two GND pins
  (5 and 11) between two heavy bars.

### Pmod orientation

- The plugs hang under the board, so the row nearest the plug edge is
  the upper row at the host, where the Pmod specification puts pins 1 to
  6.
- Pin 1 is the square pad at the left end of that row seen from above,
  and VCC (pins 6 and 12) is at the right end, beside the plug's jumper,
  as the specification's figures draw a host's port.
- The plugs are 22.86 mm (0.9 in) apart centre to centre, the pitch the
  specification sets between host ports along a board edge, which is
  where the demoboard's hosts are and, to within 0.06 mm in the model,
  the Arty's.

### The HAT ID EEPROM

- U1 is a CAT24C32, a 32 kbit I2C EEPROM, answering at address 0x50 on
  ID_SD and ID_SC (GPIO 0 and 1, header pins 27 and 28).
- R1 and R2 (3.9k) pull ID_SD and ID_SC up to 3V3 and R3 (1k) pulls WP
  up, so the EEPROM is write-protected unless JP4 is fitted.
- The chip and its resistors are on the back, just below the socket's
  body; JP4 is on the front below them, marked WP.
- What to write into the EEPROM is not part of this repository.

### The 40-pin header

Each side of the diagram reads, from the outside in: the Tiny Tapeout
signal, its direction, what the Pi 5 and the Pi 4 can do on that pin,
then the GPIO number and the header pin.

![Legend](docs/pin-map/legend.svg)

![40-pin header](docs/pin-map/40-pin-header.svg)

The per-device tables in [docs/pin-map.md](docs/pin-map.md) show which
Pi pins play each Pmod device:

| Device                                                                                                  | Plugs      |
|---------------------------------------------------------------------------------------------------------|------------|
| [UART0](docs/pin-map/device-uart0.svg), [UART1](docs/pin-map/device-uart1.svg)                          | In and Out |
| [UART2](docs/pin-map/device-uart2.svg), [UART3](docs/pin-map/device-uart3.svg)                          | Bidir      |
| [SPI Alt](docs/pin-map/device-spi-alt.svg)                                                              | In and Out |
| [SPI Top Row](docs/pin-map/device-spi-top-row.svg), [SPI Bot Row](docs/pin-map/device-spi-bot-row.svg) | Bidir      |
| [Game Pad](docs/pin-map/device-game-pad.svg)                                                            | In         |
| [VGA](docs/pin-map/device-vga.svg)                                                                      | Out        |
| [QSPI Flash and PSRAM](docs/pin-map/device-qspi-flash-and-psram.svg)                                    | Bidir      |
| [Digilent pmodsf3](docs/pin-map/device-digilent-pmodsf3.svg)                                            | Bidir      |
| [Digilent I2C Pmod](docs/pin-map/device-digilent-i2c-pmod.svg)                                          | Bidir      |

### Where it sits

- The socket stands on the Pi's header, so the adapter's underside is
  about 11 mm above the Pi: the socket's 8.5 mm and the header's 2.54 mm,
  as `scripts/make_models.py` models it.
- The plugs go into three neighbouring Pmod hosts of the board beside the
  Pi; on an Arty A7 the model puts the Arty's top face about 2.7 mm above
  the Pi's.
- The two mounting holes land on the Pi's holes beside the header.

![The board on a Pi 4B and an Arty A7](images/assembly-iso.png)

![Along the header from the pin-1 end: Pi, adapter, Arty](images/assembly-end.png)

![The plugs in the Arty's hosts](images/assembly-plugs.png)

On the Tiny Tapeout demoboard (v3 rev 3.4, the ETR board, from
[TinyTapeout/tt-demo-pcb](https://github.com/TinyTapeout/tt-demo-pcb) at
`babd080`, Apache-2.0, fetched for the render and not kept here):

- The demoboard is its real KiCad board, the Pi the simplified model.
- Every plug pad meets a host pad: the hosts are 22.86 mm apart too, and
  their tops touch the adapter's underside, the demoboard's top face
  6.68 mm below the adapter's.
- The boards meet edge to edge, half a turn apart: J2, J3 and J4 are in
  the demoboard's `OUTPUT`, `BIDIR` and `INPUT` hosts, each plug in the
  host of its own bank, which `scripts/render_assembly_tt.py` checks pad
  by pad.

![The board on a Pi 4B, its plugs in the Tiny Tapeout demoboard](images/assembly-tt-iso.png)

![The same from above](images/assembly-tt-top.png)

![The plugs in the demoboard's hosts](images/assembly-tt-plugs.png)

## Getting one made

### Parts

| Ref        | Part                                                                                | Footprint                                                                  | Side  | Qty |
|------------|-------------------------------------------------------------------------------------|----------------------------------------------------------------------------|-------|-----|
| J1         | 2x20 socket, 2.54 mm pitch, for the Pi's header                                     | `PinSocket_2x20_P2.54mm_Vertical`                                          | under | 1   |
| J2, J3, J4 | 2x6 right-angle Pmod plug (the Tiny Tapeout library's Amphenol 10129382-912001BLF)  | `PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER_HostNumbered` (this project's)  | under | 3   |
| JP1 to JP4 | 1x2 pin header, 2.54 mm pitch, with a shunt                                         | `PinHeader_1x02_P2.54mm_Vertical`                                          | top   | 4   |
| U1         | CAT24C32 I2C EEPROM                                                                 | `SOIC-8_3.9x4.9mm_P1.27mm`                                                 | back  | 1   |
| R1, R2     | 3.9k resistor                                                                       | `R_0603_1608Metric`                                                        | back  | 2   |
| R3         | 1k resistor                                                                         | `R_0603_1608Metric`                                                        | back  | 1   |
| H1, H2     | 2.75 mm unplated hole for an M2.5 screw                                             | `MountingHole_2.75mm_M2.5_Land6.2` (this project's)                        |       | 2   |

- "Under" means the part's body hangs below the board; the socket and the
  plugs are through-hole, the EEPROM and the resistors are surface-mount
  on the back, and the jumpers stand on top.
- The project's own footprints are in `rpi-pmod-adapter.pretty`; the
  others are KiCad's.

### The board

| Fact           | Value                                                                                         |
|----------------|-----------------------------------------------------------------------------------------------|
| Outline        | 65.65 x 29.5 mm, rounded corners: 0.65 mm over the HAT's 65 mm width, with no tab             |
| Layers         | 2, 1.6 mm thick                                                                               |
| Signal tracks  | 0.25 mm                                                                                       |
| Power tracks   | 0.6 mm (GND, the Pi's 3V3, each plug's VCC), with no necks; every net is one width from end to end |
| Vias           | 0.8 mm on a 0.4 mm drill, none under lettering                                                |
| Silk           | 0.8 mm text in 0.12 mm strokes; 0.15 mm or more from every pad, the edge and other silk, lettering 0.1 mm from vias, checked by DRC (`rpi-pmod-adapter.kicad_dru`) |
| Clearance      | 0.2 mm copper to copper, 0.5 mm copper to edge                                                |
| Mounting holes | 2.75 mm, unplated, on the Pi's two holes beside the header, with the HAT's 6.2 mm keep-out round each for a standoff |

![The board from below](images/pcb-bottom.png)

![The board side-on](images/pcb-side.png)

### Gerbers

The board is exported with KiCad 10's `kicad-cli`, which
`scripts/kicad10.sh` runs in KiCad's Docker image (`kicad/kicad:10.0-full`).

```sh
scripts/kicad10.sh gerbers      # Gerbers and drill files into tmp/gerbers/
```

That runs these two commands; run them yourself to change the layers or
the drill format (`scripts/kicad10.sh -- pcb export gerbers --help` lists
the options):

```sh
scripts/kicad10.sh -- pcb export gerbers -D "GIT_DESCRIBE=$(uv run --no-project python -I scripts/describe.py)" \
    -l F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
    -o tmp/gerbers/ rpi-pmod-adapter.kicad_pcb
scripts/kicad10.sh -- pcb export drill --excellon-separate-th --generate-map --map-format gerberx2 \
    -o tmp/gerbers/ rpi-pmod-adapter.kicad_pcb
```

- The front silk holds the text variable `${GIT_DESCRIBE}`, so every
  export must define it, as above, or the board says `${GIT_DESCRIBE}`;
  the script already does this for the DRC and the renders.
- In the KiCad GUI, set it under Board Setup, Text Variables before
  plotting.
- The repository holds no Gerbers: export them from the commit you want
  made, and the version on the silk will say which one that was.

## For developers

The schematic, the symbol library and the board are generated: change
`scripts/pinmap.py`, `scripts/make_schematic.py`, `scripts/make_pcb.py`
or `scripts/labels.py`, not the `.kicad_sch` or `.kicad_pcb`.  Each
script's docstring says what it does in full.

| Command                         | What it does                                                                                                              |
|---------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| `scripts/kicad10.sh schematic`  | Writes `rpi-pmod-adapter.kicad_sch` and `.kicad_sym` from the pin map (`make_schematic.py`)                               |
| `scripts/kicad10.sh check`      | ERC, then the netlist against the pin map (`check_schematic.py`), the pin map against the docs (`check_pinmap_docs.py`) and the crossings page against the pin map (`crossings.py --check`) |
| `scripts/kicad10.sh images`     | `images/schematic.svg`                                                                                                    |
| `scripts/kicad10.sh pcb`        | Writes `rpi-pmod-adapter.kicad_pcb` from the netlist and `routes.json` (`make_pcb.py`)                                    |
| `scripts/kicad10.sh route`      | Solves `routes.json` with CP-SAT (`route_pcb.py`), then runs `pcb`                                                        |
| `scripts/kicad10.sh pcb-check`  | DRC with schematic parity, then the board against its spec (`check_pcb.py`)                                               |
| `scripts/kicad10.sh pcb-images` | `images/pcb-*.png`                                                                                                        |
| `scripts/kicad10.sh assembly`   | `images/assembly-*.png`, on a simplified Pi 4B and Arty A7 (`make_models.py`, `render_assembly.py`)                       |
| `scripts/kicad10.sh assembly-tt` | `images/assembly-tt-*.png`, on a simplified Pi 4B with the plugs in the real Tiny Tapeout demoboard (`fetch_tt_demo.py`, `make_models.py`, `render_assembly_tt.py`) |
| `scripts/kicad10.sh crossings`  | Writes `docs/crossings.md` and its diagrams, the trace crossings of the pin map and of two other allocations (`crossings.py`); `--solve` minimises each afresh |
| `scripts/kicad10.sh gerbers`    | Gerbers and drill files into `tmp/gerbers/`                                                                               |
| `scripts/kicad10.sh py <file>`  | A script under KiCad's own Python, with `pcbnew`                                                                          |
| `scripts/kicad10.sh -- ...`     | Any `kicad-cli` invocation in the image                                                                                   |

- `git submodule update --init` after cloning: the Pmod plug's symbol
  comes from the `tinytapeout-kicad-libs` submodule (its footprint is
  this project's own, in `rpi-pmod-adapter.pretty`).
- The pin-map diagrams are drawn by
  [docs/pin-map/index.html](docs/pin-map/index.html), which holds the pin
  map as data; `docs/pin-map.md` says how to re-export the SVG files.

![The schematic](images/schematic.svg)

## Credits and licence

- The board's shape and the plug pitch follow Pat Deegan's
  [Tiny Tapeout demoboard to Raspberry Pi board](https://github.com/psychogenic/tinytapeout-demoboard-to-raspi).
- The Pmod symbol and footprint come from Pat Deegan's
  [tinytapeout-kicad-libs](https://github.com/psychogenic/tinytapeout-kicad-libs).
- Licensed under the Apache License, Version 2.0: see [LICENSE](LICENSE).
