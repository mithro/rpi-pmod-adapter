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

### Fitting it

1. Push the 2x20 socket under the board onto the Pi's 40-pin header, pin
   1 on pin 1; the two mounting holes land on the Pi's holes beside the
   header.
2. Push the three plugs into three neighbouring Pmod ports of the board
   beside the Pi.

| Fact                     | Value       |
|--------------------------|-------------|
| Plug pitch               | 22.86 mm    |
| Board underside above Pi | about 11 mm |
| Mounting screws          | M2.5        |

- The front silk reads with the plug edge up, as a Tiny Tapeout
  demoboard's does with the plugs in its ports.
- Pin 1 of each plug is the square pad in the row nearest the plug
  edge; VCC (pins 6 and 12) is at the other end, and the white bar
  marks the two GND pins (5 and 11).
- At a plug pad, a label such as `G16` means Pi GPIO 16.
- The version on the front says which commit the board was made from.

### On a Tiny Tapeout demoboard

Each plug's title is the title of the port it goes into: `INPUT`,
`BIDIR`, `OUTPUT`.

![The board on a Pi 4B and a Tiny Tapeout demoboard, from above](images/assembly-tt-top.png)

### On a Digilent Arty A7

The plugs are generic there: any three neighbouring ports.  The render
shows JB, JC and JD.

![The board on a Pi 4B and an Arty A7, from above](images/assembly-top.png)

### Power

| Net | Pi pins                      | State     |
|-----|------------------------------|-----------|
| 3V3 | 1, 17                        | connected |
| 5V  | 2, 4                         | open      |
| GND | 6, 9, 14, 20, 25, 30, 34, 39 | connected |

- The Pi's 3V3 feeds only the ID EEPROM and its pull-ups.
- The plugs' VCC pins are not joined to the Pi: the host board powers
  its own Pmod ports.
- Pmod pins 5 and 11 are GND and pins 6 and 12 are VCC, as on every Pmod.

### ID EEPROM

| Fact          | Value         |
|---------------|---------------|
| Part          | CAT24C32      |
| Size          | 32 kbit       |
| Bus           | I2C           |
| Address       | 0x50          |
| ID_SD         | GPIO0, pin 27 |
| ID_SC         | GPIO1, pin 28 |
| Write protect | on            |

- What to write into the EEPROM is not part of this repository.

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

![The board from below](images/pcb-bottom.png)

### Gerbers

The repository holds no Gerbers; export them from the commit you want
made with [`scripts/kicad10.sh`](scripts/kicad10.sh).  You need `git`,
Docker (the `kicad/kicad:10.0-full` image) and `uv`.

```sh
scripts/kicad10.sh gerbers
```

That writes the files below into `tmp/gerbers/` (a folder of generated
files, not kept in the repository); zip them all and upload the zip to
JLCPCB or NextPCB as the order.

| File                                | Holds             |
|-------------------------------------|-------------------|
| `rpi-pmod-adapter-F_Cu.gtl`         | front copper      |
| `rpi-pmod-adapter-B_Cu.gbl`         | back copper       |
| `rpi-pmod-adapter-F_Mask.gts`       | front solder mask |
| `rpi-pmod-adapter-B_Mask.gbs`       | back solder mask  |
| `rpi-pmod-adapter-F_Silkscreen.gto` | front silk        |
| `rpi-pmod-adapter-B_Silkscreen.gbo` | back silk         |
| `rpi-pmod-adapter-F_Paste.gtp`      | front paste       |
| `rpi-pmod-adapter-B_Paste.gbp`      | back paste        |
| `rpi-pmod-adapter-Edge_Cuts.gm1`    | outline           |
| `rpi-pmod-adapter-PTH.drl`          | plated holes      |
| `rpi-pmod-adapter-NPTH.drl`         | unplated holes    |
| `rpi-pmod-adapter-PTH-drl_map.gbr`  | plated hole map   |
| `rpi-pmod-adapter-NPTH-drl_map.gbr` | unplated hole map |
| `rpi-pmod-adapter-job.gbrjob`       | Gerber job file   |
| `bom.csv`                           | parts list        |
| `positions.csv`                     | part placement    |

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
  seen from the top, gives pin 1 of each through-hole part, and leaves
  out the parts that are not populated.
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
  board: `bom.csv` lists them as do-not-populate and `positions.csv`
  leaves them out.
- H1 and H2 are the two unplated M2.5 mounting holes; nothing is fitted.

## Credits and licence

- The board's shape and the plug pitch follow Pat Deegan's
  [Tiny Tapeout demoboard to Raspberry Pi board](https://github.com/psychogenic/tinytapeout-demoboard-to-raspi).
- The Pmod symbol and footprint come from Pat Deegan's
  [tinytapeout-kicad-libs](https://github.com/psychogenic/tinytapeout-kicad-libs).
- Licensed under the Apache License, Version 2.0: see [`LICENSE`](LICENSE).

Changing the board itself: see [`docs/DEVELOPING.md`](docs/DEVELOPING.md).
