# RPi Pmod adapter pin map

The adapter sits on a Raspberry Pi's 40-pin header and carries three Pmod
plugs. The Pi is the peripheral: it emulates the Pmod devices that a Tiny
Tapeout design expects, so each plug matches one Tiny Tapeout bank.

| Plug       | Tiny Tapeout bank | Data flow |
|------------|-------------------|-----------|
| In Pmod    | `ui_in[7:0]`      | Pi drives, chip reads |
| Out Pmod   | `uo_out[7:0]`     | chip drives, Pi reads |
| Bidir Pmod | `uio[7:0]`        | both ways |

The GPIO choice puts the hardware blocks where they help: the only SPI slave on
both chips (BSC on the Pi 4, SPI4 on the Pi 5) lands on the QSPI flash and
PSRAM signals, the two hardware UARTs land on the Tiny Tapeout UART0 and UART1
signals, and each bank sits in one PIO window on the Pi 5.

## Legend

![Legend](pin-map/legend.svg)

## 40-pin header

Each side reads, from the outside in: Tiny Tapeout signal, data direction, the
Pi 5 (PIO role and hardware block), the Pi 4 (hardware block and the ALT0 to
ALT5 functions from the BCM2711 datasheet), then the GPIO number and the
header pin. The function the design uses is drawn in its block colour with a
tick; a pin used as plain GPIO says so.

![40-pin header](pin-map/40-pin-header.svg)

## The three Pmod connectors, pin by pin

![The three Pmod connectors, pin by pin](pin-map/pmod-connectors.svg)

## One device per table

Devices that span the In and Out Pmods show both plugs, stacked.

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

## Regenerating the images

The tables are drawn by [`pin-map/index.html`](pin-map/index.html), which
holds the pin map as data. To rebuild the SVG files after changing it, open
the page in a browser, run [`pin-map/export-svg.js`](pin-map/export-svg.js)
in it, call `exportSvgs()`, and save each entry of the returned object as
`pin-map/<name>.svg`.
