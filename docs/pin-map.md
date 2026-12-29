# RPi Pmod adapter pin map

The adapter sits on a Raspberry Pi's 40-pin header and carries three Pmod
plugs.

- The Pi is the peripheral: it plays the Pmod devices a Tiny Tapeout
  design expects, so each plug carries one Tiny Tapeout bank, bit for bit.
- Every GPIO from 4 to 27 carries one bit.
- The plugs are in the order of a Tiny Tapeout demoboard's ports. The
  boards meet edge to edge, half a turn apart, so J4 goes into the
  demoboard's `INPUT` port and J2 into its `OUTPUT` port.

| Plug          | Bank          | Driver | Demoboard port |
|---------------|---------------|--------|----------------|
| J2 Out Pmod   | `uo_out[7:0]` | chip   | `OUTPUT`       |
| J3 Bidir Pmod | `uio[7:0]`    | either | `BIDIR`        |
| J4 In Pmod    | `ui_in[7:0]`  | Pi     | `INPUT`        |

On this page:

- [By plug](#by-plug): each Pmod pin's signal, GPIO and header pin.
- [By header pin](#by-header-pin): the 40-pin header, pin by pin.
- [By Pmod device](#by-pmod-device): the Pi pins that play each device.
- [Why these GPIOs](#why-these-gpios)
- [Regenerating the images](#regenerating-the-images)

## By plug

`Pi` is the pin number on the Pi's 40-pin header and `Pmod` is the plug
and its Pmod pin.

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

![The three Pmod connectors, pin by pin](pin-map/pmod-connectors.svg)

## By header pin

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

Each side of the diagram reads, from the outside in:

1. the Tiny Tapeout signal;
2. the data direction;
3. the Pi 5: PIO role and hardware block;
4. the Pi 4: hardware block and the ALT0 to ALT5 functions from the
   BCM2711 datasheet;
5. the GPIO number and the header pin.

The function the design uses is drawn in its block colour with a tick; a
pin used as plain GPIO says so.

![Legend](pin-map/legend.svg)

![40-pin header](pin-map/40-pin-header.svg)

## By Pmod device

Devices that span the In and Out Pmods show both plugs, stacked.

| Device | Plug |
|--------|------|
| [UART0](#uart0) | In, Out |
| [UART1](#uart1) | In, Out |
| [SPI Alt](#spi-alt) | In, Out |
| [Game Pad](#game-pad) | In |
| [VGA](#vga) | Out |
| [UART2](#uart2) | Bidir |
| [UART3](#uart3) | Bidir |
| [SPI Top Row](#spi-top-row) | Bidir |
| [SPI Bot Row](#spi-bot-row) | Bidir |
| [Digilent pmodsf3](#digilent-pmodsf3) | Bidir |
| [QSPI Flash and PSRAM](#qspi-flash-and-psram) | Bidir |
| [Digilent I2C Pmod](#digilent-i2c-pmod) | Bidir |

### UART0

![UART0](pin-map/device-uart0.svg)

### UART1

![UART1](pin-map/device-uart1.svg)

### SPI Alt

![SPI Alt](pin-map/device-spi-alt.svg)

### Game Pad

![Game Pad](pin-map/device-game-pad.svg)

### VGA

![VGA](pin-map/device-vga.svg)

### UART2

![UART2](pin-map/device-uart2.svg)

### UART3

![UART3](pin-map/device-uart3.svg)

### SPI Top Row

![SPI Top Row](pin-map/device-spi-top-row.svg)

### SPI Bot Row

![SPI Bot Row](pin-map/device-spi-bot-row.svg)

### Digilent pmodsf3

![Digilent pmodsf3](pin-map/device-digilent-pmodsf3.svg)

### QSPI Flash and PSRAM

![QSPI Flash and PSRAM](pin-map/device-qspi-flash-and-psram.svg)

### Digilent I2C Pmod

![Digilent I2C Pmod](pin-map/device-digilent-i2c-pmod.svg)

## Why these GPIOs

The GPIOs are chosen so the Pi's hardware blocks land where they help:

- The only SPI slave on both chips (BSC on the Pi 4, SPI4 on the Pi 5) is
  on the QSPI flash and PSRAM signals.
- The two hardware UARTs are on the Tiny Tapeout UART0 and UART1 signals.
- Each bank sits inside one PIO window on the Pi 5: the In bank's OUT
  window is GPIO 14 to 27, with GPIO 4 its SET pin.

[crossings.md](crossings.md) shows why each bank has the GPIOs it has:
the allocation with the fewest trace crossings that keeps the Bidir
bank's PIO roles.

## Regenerating the images

The tables are drawn by [`pin-map/index.html`](pin-map/index.html), which
holds the pin map as data. To rebuild the SVG files after changing it, open
the page in a browser, run [`pin-map/export-svg.js`](pin-map/export-svg.js)
in it, call `exportSvgs()`, and save each entry of the returned object as
`pin-map/<name>.svg`.
