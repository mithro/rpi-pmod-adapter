# RPi Pmod adapter

A Raspberry Pi HAT that sits on the Pi's 40-pin header and presents three
Pmod plugs, one for each Tiny Tapeout bank.  The plugs go straight into
the Pmod ports of a Tiny Tapeout demoboard or a Digilent Arty A7.

![The board from above](images/pcb-top.png)

- [Pin map](#pin-map): for people using the fpgas.online site who want
  to know how the Raspberry Pi's pins map to the connected hardware,
  such as Tiny Tapeout and Arty boards.
- [Using a board](#using-a-board): for people with boards in hand,
  fitting one to a Pi to connect a Pmod board, such as an fpgas.online
  installer.
- [Getting boards made](#getting-boards-made): for people getting a
  batch made at JLCPCB or NextPCB.

## Pin map

- The Pi is the peripheral: it plays the Pmod devices a Tiny Tapeout
  design expects, so each plug carries one Tiny Tapeout bank, bit for bit.
- Every GPIO from 4 to 27 carries one bit.

| Plug          | Bank          | Driver | Demoboard port |
|---------------|---------------|--------|----------------|
| J2 Out Pmod   | `uo_out[7:0]` | chip   | `OUTPUT`       |
| J3 Bidir Pmod | `uio[7:0]`    | either | `BIDIR`        |
| J4 In Pmod    | `ui_in[7:0]`  | Pi     | `INPUT`        |

- The plugs are in the order of a Tiny Tapeout demoboard's ports. The
  boards meet edge to edge, half a turn apart, so J4 goes into the
  demoboard's `INPUT` port and J2 into its `OUTPUT` port.

In the tables below, `Pi` is the pin number on the Pi's 40-pin header and
`Pmod` is the plug and its Pmod pin.

### Out Pmod (J2)

| Pmod  | Signal      | GPIO   | Pi |
|-------|-------------|--------|----|
| J2-1  | `uo_out[0]` | GPIO5  | 29 |
| J2-2  | `uo_out[1]` | GPIO26 | 37 |
| J2-3  | `uo_out[2]` | GPIO16 | 36 |
| J2-4  | `uo_out[3]` | GPIO25 | 22 |
| J2-5  | GND         |        |    |
| J2-6  | VCC         |        |    |
| J2-7  | `uo_out[4]` | GPIO15 | 10 |
| J2-8  | `uo_out[5]` | GPIO21 | 40 |
| J2-9  | `uo_out[6]` | GPIO20 | 38 |
| J2-10 | `uo_out[7]` | GPIO19 | 35 |
| J2-11 | GND         |        |    |
| J2-12 | VCC         |        |    |

### Bidir Pmod (J3)

| Pmod  | Signal   | GPIO   | Pi |
|-------|----------|--------|----|
| J3-1  | `uio[0]` | GPIO8  | 24 |
| J3-2  | `uio[1]` | GPIO10 | 19 |
| J3-3  | `uio[2]` | GPIO9  | 21 |
| J3-4  | `uio[3]` | GPIO11 | 23 |
| J3-5  | GND      |        |    |
| J3-6  | VCC      |        |    |
| J3-7  | `uio[4]` | GPIO13 | 33 |
| J3-8  | `uio[5]` | GPIO12 | 32 |
| J3-9  | `uio[6]` | GPIO6  | 31 |
| J3-10 | `uio[7]` | GPIO7  | 26 |
| J3-11 | GND      |        |    |
| J3-12 | VCC      |        |    |

### In Pmod (J4)

| Pmod  | Signal     | GPIO   | Pi |
|-------|------------|--------|----|
| J4-1  | `ui_in[0]` | GPIO24 | 18 |
| J4-2  | `ui_in[1]` | GPIO23 | 16 |
| J4-3  | `ui_in[2]` | GPIO18 | 12 |
| J4-4  | `ui_in[3]` | GPIO14 | 8  |
| J4-5  | GND        |        |    |
| J4-6  | VCC        |        |    |
| J4-7  | `ui_in[4]` | GPIO22 | 15 |
| J4-8  | `ui_in[5]` | GPIO27 | 13 |
| J4-9  | `ui_in[6]` | GPIO17 | 11 |
| J4-10 | `ui_in[7]` | GPIO4  | 7  |
| J4-11 | GND        |        |    |
| J4-12 | VCC        |        |    |

### By header pin

`Name` is the Pi's own name for the pin; `open` is a pin the board does
not connect.

| Signal      | Name          | Pi | Pi | Name            | Signal      |
|-------------|---------------|----|----|-----------------|-------------|
| 3V3         | 3V3           | 1  | 2  | 5V              | open        |
| open        | GPIO2/SDA     | 3  | 4  | 5V              | open        |
| open        | GPIO3/SCL     | 5  | 6  | GND             | GND         |
| `ui_in[7]`  | GPIO4/GPCLK0  | 7  | 8  | GPIO14/TXD      | `ui_in[3]`  |
| GND         | GND           | 9  | 10 | GPIO15/RXD      | `uo_out[4]` |
| `ui_in[6]`  | GPIO17        | 11 | 12 | GPIO18/PCM_CLK  | `ui_in[2]`  |
| `ui_in[5]`  | GPIO27        | 13 | 14 | GND             | GND         |
| `ui_in[4]`  | GPIO22        | 15 | 16 | GPIO23          | `ui_in[1]`  |
| 3V3         | 3V3           | 17 | 18 | GPIO24          | `ui_in[0]`  |
| `uio[1]`    | GPIO10/MOSI   | 19 | 20 | GND             | GND         |
| `uio[2]`    | GPIO9/MISO    | 21 | 22 | GPIO25          | `uo_out[3]` |
| `uio[3]`    | GPIO11/SCLK   | 23 | 24 | GPIO8/CE0       | `uio[0]`    |
| GND         | GND           | 25 | 26 | GPIO7/CE1       | `uio[7]`    |
| ID_SD       | GPIO0/ID_SD   | 27 | 28 | GPIO1/ID_SC     | ID_SC       |
| `uo_out[0]` | GPIO5         | 29 | 30 | GND             | GND         |
| `uio[6]`    | GPIO6         | 31 | 32 | GPIO12/PWM0     | `uio[5]`    |
| `uio[4]`    | GPIO13/PWM1   | 33 | 34 | GND             | GND         |
| `uo_out[7]` | GPIO19/PCM_FS | 35 | 36 | GPIO16          | `uo_out[2]` |
| `uo_out[1]` | GPIO26        | 37 | 38 | GPIO20/PCM_DIN  | `uo_out[6]` |
| GND         | GND           | 39 | 40 | GPIO21/PCM_DOUT | `uo_out[5]` |


![40-pin header](docs/pin-map/40-pin-header.svg)

![Legend](docs/pin-map/legend.svg)

![The three Pmod connectors, pin by pin](docs/pin-map/pmod-connectors.svg)

### By Pmod device

Each link is a diagram of the Pi pins that play that device;
[docs/pin-map.md](docs/pin-map.md) shows them all on one page.

| Device                 | Plug    |
|------------------------|---------|
| [UART0]                | In, Out |
| [UART1]                | In, Out |
| [SPI Alt]              | In, Out |
| [Game Pad]             | In      |
| [VGA]                  | Out     |
| [UART2]                | Bidir   |
| [UART3]                | Bidir   |
| [SPI Top Row]          | Bidir   |
| [SPI Bot Row]          | Bidir   |
| [Digilent pmodsf3]     | Bidir   |
| [QSPI Flash and PSRAM] | Bidir   |
| [Digilent I2C Pmod]    | Bidir   |

[UART0]: docs/pin-map/device-uart0.svg
[UART1]: docs/pin-map/device-uart1.svg
[SPI Alt]: docs/pin-map/device-spi-alt.svg
[Game Pad]: docs/pin-map/device-game-pad.svg
[VGA]: docs/pin-map/device-vga.svg
[UART2]: docs/pin-map/device-uart2.svg
[UART3]: docs/pin-map/device-uart3.svg
[SPI Top Row]: docs/pin-map/device-spi-top-row.svg
[SPI Bot Row]: docs/pin-map/device-spi-bot-row.svg
[Digilent pmodsf3]: docs/pin-map/device-digilent-pmodsf3.svg
[QSPI Flash and PSRAM]: docs/pin-map/device-qspi-flash-and-psram.svg
[Digilent I2C Pmod]: docs/pin-map/device-digilent-i2c-pmod.svg

The GPIOs are chosen so the Pi's hardware blocks land where they help:

- The SPI slave (BSC on the Pi 4, SPI4 on the Pi 5) is on the QSPI flash
  and PSRAM signals.
- The two hardware UARTs are on the Tiny Tapeout UART0 and UART1 signals.
- Each bank sits inside one PIO window on the Pi 5: the In bank's OUT
  window is GPIO 14 to 27, with GPIO 4 its SET pin.

[docs/crossings.md](docs/crossings.md) shows why each bank has the
GPIOs it has: the allocation with the fewest trace crossings that keeps
the Bidir bank's PIO roles.

## Using a board

![The board on a Pi 4B, its plugs in a Tiny Tapeout demoboard](images/assembly-tt-iso.png)

### Fitting it

1. Push the 2x20 socket under the board onto the Pi's 40-pin header, pin
   1 on pin 1; the two mounting holes land on the Pi's holes beside the
   header.
2. Leave JP1, JP2 and JP3 open unless the host does not power its own
   Pmod VCC pins (see [Jumpers](#jumpers)).
3. Push the three plugs into three neighbouring Pmod ports of the board
   beside the Pi. On a Tiny Tapeout demoboard each plug's title is the
   title of the port it goes into: `INPUT`, `BIDIR`, `OUTPUT`.

| Fact                     | Value       |
|--------------------------|-------------|
| Plug pitch               | 22.86 mm    |
| Board underside above Pi | about 11 mm |
| Mounting screws          | M2.5        |
| Arty A7 ports (as drawn) | JB, JC, JD  |

- The front silk reads with the plug edge up, as a Tiny Tapeout
  demoboard's does with the plugs in its ports.
- Pin 1 of each plug is the square pad in the row nearest the plug
  edge; VCC (pins 6 and 12) is at the other end, beside the plug's
  jumper, and the white bar marks the two GND pins (5 and 11).
- At a plug pad, a label such as `G16` means Pi GPIO 16.
- The version on the front says which commit the board was made from.

![The same from above](images/assembly-tt-top.png)

On a Digilent Arty A7 (the plugs are generic there: any three
neighbouring ports):

![The board on a Pi 4B and an Arty A7](images/assembly-iso.png)

![Along the header from the pin-1 end: Pi, adapter, Arty](images/assembly-end.png)

### Jumpers

All four are 2-pin headers, open unless you fit a shunt.

| Ref | For    | Fitted   | Open            |
|-----|--------|----------|-----------------|
| JP1 | J2 VCC | Pi 3V3   | unconnected     |
| JP2 | J3 VCC | Pi 3V3   | unconnected     |
| JP3 | J4 VCC | Pi 3V3   | unconnected     |
| JP4 | EEPROM | writable | write-protected |

- Fit JP1 to JP3 only for a host that does not power its own Pmod VCC
  pins.
- With a host that does, keep them open: a shunt would tie the host's
  3V3 to the Pi's.
- Each jumper sits beside its plug, on the plug's VCC side; JP4 is
  between the `OUTPUT` and `BIDIR` titles.
- The four jumpers are not populated: the board comes with their holes
  empty.  Solder a 1x2 header under the board, with every other part,
  where one is wanted; the pins are named on the top.

### Power

| Net | Pi pins                      | State     |
|-----|------------------------------|-----------|
| 3V3 | 1, 17                        | connected |
| 5V  | 2, 4                         | open      |
| GND | 6, 9, 14, 20, 25, 30, 34, 39 | connected |

- The Pi's 3V3 feeds the ID EEPROM and its pull-ups, and a plug's VCC
  pins only through that plug's jumper.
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
| Write protect | on, JP4 open  |

- Fit a shunt on JP4 to let the Pi write the EEPROM.
- What to write into the EEPROM is not part of this repository.

## Getting boards made

![The board from below](images/pcb-bottom.png)

### Gerbers

The repository holds no Gerbers; export them from the commit you want
made.  You need `git`, Docker (the `kicad/kicad:10.0-full` image) and
`uv`.

```sh
scripts/kicad10.sh gerbers
```

That writes these into `tmp/gerbers/`; zip them all and upload the zip
to JLCPCB or NextPCB as the order.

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
- `bom.csv` and `positions.csv` are for an assembly service.  They name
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
| JP1 to JP4 | 4 | 1x2 header  | 2.54 mm pitch  | through-hole | under |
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
- JP1 to JP4 are marked do-not-populate: an assembly service leaves
  them off, and `bom.csv` says so.  Solder a 1x2 header where a jumper
  is wanted; each wants a 2.54 mm shunt when used.
- H1 and H2 are the two unplated M2.5 mounting holes; nothing is fitted.

## Credits and licence

- The board's shape and the plug pitch follow Pat Deegan's
  [Tiny Tapeout demoboard to Raspberry Pi board](https://github.com/psychogenic/tinytapeout-demoboard-to-raspi).
- The Pmod symbol and footprint come from Pat Deegan's
  [tinytapeout-kicad-libs](https://github.com/psychogenic/tinytapeout-kicad-libs).
- Licensed under the Apache License, Version 2.0: see [LICENSE](LICENSE).

Changing the board itself: see [docs/DEVELOPING.md](docs/DEVELOPING.md).
