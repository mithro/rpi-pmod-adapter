# Trace crossings between the Pi header and the Pmod plugs

These diagrams ask how far the choice of GPIO for each Tiny Tapeout signal
can untangle the board. The first is the board as built, with
[the pin map](pin-map.md) it has now. The second is every bank on the GPIOs it
had before the plugs were put in the demoboard's order, and the third the fewest
crossings any allocation reaches; neither is applied.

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

| Pin map | Crossings | Between plugs | Self-crossings | Out | Bidir | In |
|---|---|---|---|---|---|---|
| The pin map as built | 43 | 23 | 20 | 11 | 9 | 0 |
| Every bank on the GPIOs it had before the plugs were reordered | 128 | 112 | 16 | 7 | 9 | 0 |
| Any GPIO on any bank | 37 | 16 | 21 | 12 | 9 | 0 |

## The pin map as built

The board as it is. The plugs are in the order of the Tiny Tapeout demoboard's hosts, which the board meets half a turn round: Out, Bidir, In along the plug edge as drawn. The Bidir bank keeps the GPIOs of its Pi 5 PIO roles (QSPI data on GPIO 9, 10, 12, 13, chip selects on 8, 6, 7); the In and Out banks share the rest so that the fewest lines cross. The In bank's PIO OUT window is GPIO 14 to 27, with GPIO 4 its SET pin; the other GPIOs inside that window are the Out bank's, which the Pi only reads.

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Out | 5 | 26 | 16 | 25 | 15 | 21 | 20 | 19 |
| Bidir | 8 | 10 | 9 | 11 | 13 | 12 | 6 | 7 |
| In | 24 | 23 | 18 | 14 | 22 | 27 | 17 | 4 |

![The pin map as built](crossings/current.svg)

## Every bank on the GPIOs it had before the plugs were reordered

The In bank on GPIO 14 and 16 to 21, its PIO OUT window when the In plug was at the other end of the board. Four of those GPIOs are at the far end of the header from the In plug now, and six of the Out bank's are far from the Out plug: the lines cross three times as often, and the board could not be routed this way without a short.

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Out | 5 | 26 | 24 | 23 | 15 | 25 | 22 | 27 |
| Bidir | 8 | 10 | 9 | 11 | 13 | 12 | 6 | 7 |
| In | 21 | 16 | 18 | 14 | 20 | 19 | 17 | 4 |

![Every bank on the GPIOs it had before the plugs were reordered](crossings/banks-kept.svg)

## Any GPIO on any bank

The Bidir bank's PIO roles given up too: GPIO 13 and 7's bits go to GPIO 6 and 25, so the QSPI data is no longer on neighbouring GPIOs. Six crossings fewer than the board has.

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Out | 5 | 26 | 19 | 13 | 15 | 21 | 20 | 16 |
| Bidir | 8 | 10 | 9 | 11 | 6 | 12 | 7 | 25 |
| In | 24 | 23 | 18 | 14 | 22 | 27 | 17 | 4 |

![Any GPIO on any bank](crossings/any-bank.svg)
