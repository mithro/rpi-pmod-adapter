# Changing the board

For people changing the adapter itself.  To use a board or to have some
made, the [README](../README.md) is all you need.

- [Generating and checking](#generating-and-checking)
- [Exporting](#exporting)
- [The copper](#the-copper)
- [The silk screen](#the-silk-screen)
- [The footprints](#the-footprints)
- [The mechanical model](#the-mechanical-model)
- [The pin-map diagrams](#the-pin-map-diagrams)

## Generating and checking

The schematic, the symbol library and the board are generated: change
`scripts/pinmap.py`, `scripts/make_schematic.py`, `scripts/make_pcb.py`
or `scripts/labels.py`, not the `.kicad_sch` or `.kicad_pcb`.  Each
script's docstring says what it does in full.

Everything runs through `scripts/kicad10.sh`, which runs KiCad 10's
`kicad-cli` in KiCad's Docker image (`kicad/kicad:10.0-full`).

| Command                         | What it does                                                                                                              |
|---------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| `scripts/kicad10.sh schematic`  | Writes `rpi-pmod-adapter.kicad_sch` and `.kicad_sym` from the pin map (`make_schematic.py`)                               |
| `scripts/kicad10.sh check`      | ERC, then the netlist against the pin map (`check_schematic.py`) and the pin map against the docs (`check_pinmap_docs.py`) |
| `scripts/kicad10.sh images`     | `images/schematic.svg`                                                                                                    |
| `scripts/kicad10.sh pcb`        | Writes `rpi-pmod-adapter.kicad_pcb` from the netlist and `routes.json` (`make_pcb.py`)                                    |
| `scripts/kicad10.sh route`      | Solves `routes.json` with CP-SAT (`route_pcb.py`), then runs `pcb`                                                        |
| `scripts/kicad10.sh pcb-check`  | DRC with schematic parity, then the board against its spec (`check_pcb.py`)                                               |
| `scripts/kicad10.sh pcb-images` | `images/pcb-*.png`                                                                                                        |
| `scripts/kicad10.sh assembly`   | `images/assembly-*.png`, on a simplified Pi 4B and Arty A7 (`make_models.py`, `render_assembly.py`)                       |
| `scripts/kicad10.sh gerbers`    | Gerbers and drill files into `tmp/gerbers/`                                                                               |
| `scripts/kicad10.sh py <file>`  | A script under KiCad's own Python, with `pcbnew`                                                                          |
| `scripts/kicad10.sh -- ...`     | Any `kicad-cli` invocation in the image                                                                                   |

- `git submodule update --init` after cloning: the Pmod plug's symbol
  comes from the `tinytapeout-kicad-libs` submodule (its footprint is
  this project's own, in `rpi-pmod-adapter.pretty`).  Without it the ERC
  in `check` warns that the `TinyTapeout` symbol library was not found.

![The schematic](../images/schematic.svg)

## Exporting

`scripts/kicad10.sh gerbers` runs these two commands; run them yourself
to change the layers or the drill format (`scripts/kicad10.sh -- pcb
export gerbers --help` lists the options):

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
- The version is the output of `git describe` for the commit the board
  was exported from; `-dirty` on the end means a tracked file other than
  a render was modified at export (`scripts/describe.py`).

## The copper

| Fact           | Value                                                                                         |
|----------------|-----------------------------------------------------------------------------------------------|
| Outline        | 65.65 x 29.5 mm, rounded corners: 0.65 mm over the HAT's 65 mm width, with no tab             |
| Layers         | 2, 1.6 mm thick                                                                               |
| Signal tracks  | 0.25 mm                                                                                       |
| Power tracks   | 0.6 mm (GND, the Pi's 3V3, each plug's VCC), necked to 0.38 mm beside the 1.7 mm header pads, 0.25 mm in the last resort |
| Vias           | 0.8 mm on a 0.4 mm drill                                                                      |
| Clearance      | 0.2 mm copper to copper, 0.5 mm copper to edge                                                |
| Mounting holes | 2.75 mm, unplated, on the Pi's two holes beside the header, with the HAT's 6.2 mm keep-out round each for a standoff |

The widths and clearances are set in `scripts/copper.py`; the outline and
the thickness in `scripts/make_pcb.py`.

## The silk screen

The labels are laid out by `scripts/labels.py`.

- `G16` at a plug pad means Pi GPIO 16; the labels sit below the pin 1-6
  row and above the pin 7-12 row, with the plug's title above both.
- The plug titles are `In Pmod ui_in (ui)`, `Out Pmod uo_out (uo)` and
  `Bidir Pmod uio (io)`.
- Under the socket are two bands of upright text, one per socket row:
  the nearer band names the even pins (2 to 40) and the farther the odd
  (1 to 39), as the legend at the right end says.
- A socket label is the Tiny Tapeout signal the Pi's pin carries, `ui0`,
  `uo0` or `io0` for bit 0 of `ui_in`, `uo_out` or `uio`, or its rail;
  `nc` is a pin the board leaves open.
- Every `GND` label is knocked out of a solid block, and every `VCC`,
  `3V3` or `5V` label is boxed, so the rails stand out from the signals.
- On each VCC jumper, the pin labelled `VCC`, the one further from the
  plug edge in line with the plug's pins 7 to 12, is the plug's VCC; the
  pin labelled `3V3`, nearest the plug edge, is the Pi's.
- JP4 is on the front, in the socket's label bands at pins 27 and 28.
- On the back, the `ID EEPROM` label marks the EEPROM cluster, with the
  board's title to its right.

## The footprints

| Ref        | Footprint                                                                  |
|------------|----------------------------------------------------------------------------|
| J1         | `PinSocket_2x20_P2.54mm_Vertical`                                          |
| J2, J3, J4 | `PinHeader_2x06_P2.54mm_PMODPeriph2B_UNDER_HostNumbered` (this project's)  |
| JP1 to JP4 | `PinHeader_1x02_P2.54mm_Vertical`                                          |
| U1         | `SOIC-8_3.9x4.9mm_P1.27mm`                                                 |
| R1, R2, R3 | `R_0603_1608Metric`                                                        |
| H1, H2     | `MountingHole_2.75mm_M2.5_Land6.2` (this project's)                        |

- The project's own footprints are in `rpi-pmod-adapter.pretty`; the
  others are KiCad's.
- The plugs are 22.86 mm (0.9 in) apart centre to centre, the pitch the
  Pmod specification sets between host ports along a board edge, which
  is where the demoboard's hosts are and, to within 0.06 mm in the
  model, the Arty's.
- The plugs hang under the board, so the row nearest the plug edge is
  the upper row at the host, where the Pmod specification puts pins 1 to
  6; VCC (pins 6 and 12) is at the right end seen from above, beside the
  plug's jumper, as the specification's figures draw a host's port.

## The mechanical model

`scripts/make_models.py` models a simplified Pi 4B and Arty A7 round the
board, and `scripts/render_assembly.py` attaches them for the
`images/assembly-*.png` renders.

- The socket stands on the Pi's header, so the adapter's underside is
  about 11 mm above the Pi: the socket's 8.5 mm and the header's 2.54 mm.
- On an Arty A7 the model puts the plugs in JB, JC and JD and the Arty's
  top face about 2.7 mm above the Pi's.

## The pin-map diagrams

- The pin-map diagrams are drawn by
  [pin-map/index.html](pin-map/index.html), which holds the pin map as
  data; [pin-map.md](pin-map.md) says how to re-export the SVG files.
- `scripts/check_pinmap_docs.py` (part of `scripts/kicad10.sh check`)
  ties that page to `scripts/pinmap.py`.
- The GPIOs are chosen so the Pi's hardware blocks land where they help:
  the SPI slave (BSC on the Pi 4, SPI4 on the Pi 5) on the QSPI flash and
  PSRAM signals, the two hardware UARTs on the Tiny Tapeout UART0 and
  UART1 signals, and each bank inside one PIO window on the Pi 5.
