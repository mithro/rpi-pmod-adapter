# Trace crossings between the Pi header and the Pmod plugs

These diagrams ask how far the choice of GPIO for each Tiny Tapeout signal
can untangle the board. Only the first is the board as built: the others are
alternatives that were examined, and none has been applied to
[the pin map](pin-map.md).

This page and its diagrams are written by
[`scripts/crossings.py`](../scripts/crossings.py): run `scripts/kicad10.sh crossings`.

## How to read a diagram

- Every pin of the 40-pin header and of the three plugs is drawn at its real
  position along the board.
- Each signal is one vertical line from its header pin, one horizontal track,
  and one vertical line to its plug pin.
- A line to a pin in the far row passes through the gap left or right of its
  column, and a gap takes one line at most.
- A yellow dot marks a self-crossing: two signals of the same plug crossing.
  Crossings between plugs, and with GND and 3V3, are counted but not marked.
- A black square marks a GPIO held on its bit by a hardware block: the two
  UARTs and the SPI slave.

The counts are the fewest possible for each pin map under these rules. On the
real board a crossing is a change of layer, not a short.

## What every pin map keeps

- A plug carries one Tiny Tapeout bank, bit *n* on the Pmod pin of bit *n*,
  and the plugs stay where they are.
- GPIO 0 and 1 are the ID EEPROM's.
- A hardware UART's TX is `ui_in[3]` and its RX `uo_out[4]`; the other's are
  `ui_in[7]` and `uo_out[0]`. The two UARTs may trade places, which improved
  none of the cases.
- The SPI slave is on `uio[0]` to `uio[3]`.

## Results

| Pin map | Self-crossings | In | Out | Bidir | Between plugs |
|---|---|---|---|---|---|
| The pin map as built | 28 | 6 | 12 | 10 | 113 |
| PIO roles kept, bits re-ordered inside each plug | 16 | 0 | 7 | 9 | 113 |
| GPIOs may change plug, GPIO 2 and 3 open | 13 | 0 | 6 | 7 | 72 |
| GPIOs may change plug, GPIO 2 and 3 used | 11 | 0 | 4 | 7 | 67 |

## The pin map as built

The board as it is.

![The pin map as built](crossings/current.svg)

## PIO roles kept, bits re-ordered inside each plug

Each GPIO stays in its plug, so each bank stays in its Pi 5 PIO window; only the order of the bits inside a plug changes. GPIO 12 and 13 trade their QSPI data bits.

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| In | 21 | 16 | 18 | 14 | 20 | 19 | 17 | 4 |
| Out | 5 | 26 | 24 | 23 | 15 | 25 | 22 | 27 |
| Bidir | 8 | 10 | 9 | 11 | 13 | 12 | 6 | 7 |

![PIO roles kept, bits re-ordered inside each plug](crossings/pio-kept.svg)

## GPIOs may change plug, GPIO 2 and 3 open

The PIO windows are given up: five GPIOs change plug.

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| In | 26 | 16 | 13 | 14 | 21 | 20 | 19 | 4 |
| Out | 5 | 7 | 24 | 23 | 15 | 25 | 22 | 27 |
| Bidir | 8 | 10 | 9 | 11 | 12 | 6 | 17 | 18 |

![GPIOs may change plug, GPIO 2 and 3 open](crossings/swap-gpio-2-3-open.svg)

## GPIOs may change plug, GPIO 2 and 3 used

As above, with GPIO 2 and 3 also carrying signals and two other GPIOs left open. Both land on chip outputs, which would then drive the Pi's fixed 1.8 kΩ pull-ups on those pins.

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| In | 21 | 19 | 6 | 14 | 26 | 20 | 16 | 4 |
| Out | 5 | 7 | 23 | 2 | 15 | 25 | 22 | 3 |
| Bidir | 8 | 10 | 9 | 11 | 12 | 27 | 18 | 17 |

![GPIOs may change plug, GPIO 2 and 3 used](crossings/swap-gpio-2-3-used.svg)
