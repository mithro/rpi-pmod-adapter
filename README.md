# RPi Pmod adapter

A Raspberry Pi HAT that sits on the Pi's 40-pin header and presents three
Pmod plugs, one for each Tiny Tapeout bank.  The plugs go straight into
the Pmod ports of a Tiny Tapeout demoboard or a Digilent Arty A7.

![The board from above](images/pcb-top.png)

- [Using a board](#using-a-board): for people with boards in hand,
  fitting one to a Pi to connect a Pmod board, such as an fpgas.online
  installer.
- [Pin map](#pin-map): for people using the fpgas.online site who want
  to know how the Raspberry Pi's pins map to the connected hardware,
  such as Tiny Tapeout and Arty boards.
- [Getting boards made](#getting-boards-made): for people getting a
  batch made at JLCPCB or NextPCB.

## Using a board

![The board on a Pi 4B, its plugs in a Tiny Tapeout demoboard](images/assembly-tt-iso.png)

| Tiny Tapeout demoboard | Digilent Arty A7 |
|------------------------|------------------|
| ![The board on a Pi 4B and a Tiny Tapeout demoboard, from above](images/assembly-tt-top.png) | ![The board on a Pi 4B and an Arty A7, from above](images/assembly-top.png) |
| Each plug's title is the title of the port it goes into: `INPUT`, `BIDIR`, `OUTPUT`. | Any three neighbouring ports; the render shows JB, JC and JD. |

## Pin map

Each plug carries one Tiny Tapeout bank, bit for bit, on GPIO 4 to 27.

| Plug          | Bank          | Demoboard port |
|---------------|---------------|----------------|
| J2 Out Pmod   | `uo_out[7:0]` | `OUTPUT`       |
| J3 Bidir Pmod | `uio[7:0]`    | `BIDIR`        |
| J4 In Pmod    | `ui_in[7:0]`  | `INPUT`        |

The whole pin map is in [`docs/pin-map.md`](docs/pin-map.md): every
Pmod pin and header pin, and the Pi pins that play each Pmod device.

## Getting boards made

<table>
  <tr>
    <td colspan="2" align="center"><img src="images/pcb-bottom.png" width="100%" alt="The board from below"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">The underside, where every part is fitted</td>
  </tr>
  <tr>
    <td colspan="2" align="center"><img src="images/copper-both.svg" width="100%" alt="Both copper layers"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">Both copper layers from below, as in the render: back blue over front red; rings on the Pi header's GND (green), 3V3 (orange) and 5V (purple) pins</td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="images/copper-top.svg" width="100%" alt="Front copper and silk"></td>
    <td width="50%" align="center"><img src="images/copper-bottom.svg" width="100%" alt="Back copper and silk"></td>
  </tr>
  <tr>
    <td align="center">Top</td>
    <td align="center">Bottom</td>
  </tr>
</table>

All four have the plug edge up.

### Gerbers

The repository holds no Gerbers; export them from the commit you want
made with [`scripts/kicad10.sh`](scripts/kicad10.sh).  You need `git`,
Docker (the `kicad/kicad:10.0-full` image) and `uv`.

```sh
scripts/kicad10.sh gerbers
```

That writes the Gerbers, the drill files, `bom.csv` and `positions.csv`
into `tmp/gerbers/` (a folder of generated files, not kept in the
repository); zip them all and upload the zip to JLCPCB or NextPCB as the
order.

- The script puts the commit's `git describe` on the front silk, so each
  board says which commit it was made from.
- The drill files are Excellon.

### Order form

| Field          | Value           |
|----------------|-----------------|
| Layers         | 2               |
| Size           | 65.65 x 29.5 mm |
| Thickness      | 1.6 mm          |
| Corner radius  | 1.5 mm          |
| Min track      | 0.25 mm         |
| Min spacing    | 0.2 mm          |
| Copper to edge | 0.5 mm          |
| Via pad        | 0.8 mm          |
| Min drill      | 0.4 mm          |
| Plated holes   | 85              |
| Unplated holes | 2 x 2.75 mm     |

- The repository does not set a surface finish, a copper weight or a
  solder-mask colour: choose them on the order form.
- `bom.csv` and `positions.csv`, which
  [`scripts/make_fab.py`](scripts/make_fab.py) writes, are for an
  assembly service.  They name
  the connectors and resistors generically (a 2.54 mm pin socket or pin
  header of a size, a resistor of a value), so any maker's part of that
  shape fits; the EEPROM is named by its type.
- Every part is fitted on the bottom of the board; nothing is placed on
  the top.  `positions.csv` is in mm from the board's bottom-left corner
  seen from the top and gives pin 1 of each through-hole part.
- Header pins 2 and 4 (5V, joined to nothing) are plated holes with a
  pad on the front only.  A board house's checker may flag the two
  holes as having no pad on the back: that is intended, and they must
  not be given one, as 3V3 passes beside pin 2 there.

### Parts

| Ref        | # | Part        | Value or type  | Mount        | Side  |
|------------|---|-------------|----------------|--------------|-------|
| J1         | 1 | 2x20 socket | 2.54 mm pitch  | through-hole | under |
| J2, J3, J4 | 3 | 2x6 plug    | right-angle    | through-hole | under |
| U1         | 1 | I2C EEPROM  | CAT24C32, SOIC | surface      | back  |
| R1, R2     | 2 | Resistor    | 3.9k, 0603     | surface      | back  |
| R3         | 1 | Resistor    | 1k, 0603       | surface      | back  |

- `#` is the quantity per board.
- "Under" means the part's body hangs below the board; the "back" parts
  are surface-mount on the underside.
- Every connector is a generic 2.54 mm part: the plugs are 2x6
  right-angle pin headers (the Tiny Tapeout library's footprint is drawn
  for Amphenol's 10129382-912001BLF, one such part).
- U1 is SOIC-8, 3.9 x 4.9 mm body, 1.27 mm pitch.
- Nothing is fitted at JP1 to JP4, the four 2-pin positions on the
  board: they are in neither `bom.csv` nor `positions.csv`.
- H1 and H2 are the two unplated M2.5 mounting holes; nothing is fitted.

## Credits and licence

- The board's shape and the plug pitch follow Pat Deegan's
  [Tiny Tapeout demoboard to Raspberry Pi board](https://github.com/psychogenic/tinytapeout-demoboard-to-raspi).
- The Pmod symbol and footprint come from Pat Deegan's
  [tinytapeout-kicad-libs](https://github.com/psychogenic/tinytapeout-kicad-libs).
- Licensed under the Apache License, Version 2.0: see [`LICENSE`](LICENSE).

Changing the board itself: see [`docs/DEVELOPING.md`](docs/DEVELOPING.md).
