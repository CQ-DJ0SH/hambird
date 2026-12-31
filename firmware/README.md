# HamBird receiver firmware

Firmware for the HamBird receiver with the STM32WLE5CC, a PlatformIO project (Arduino core for STM32, RadioLib).
Bootloader, update logic and deep sleep are taken from the [cybersnip](https://github.com/CQ-DJ0SH/cybersnip) firmware.

Status: compiles, logic tested on the computer, **never run on hardware**. There is no board yet.

## Setup

1. Open the `firmware` folder in VSCodium or VS Code with the extension "PlatformIO IDE", or use `pio` on the command line.
2. During the first build, PlatformIO downloads the compiler and libraries (about 2 GB).

| Environment | Purpose |
|---|---|
| `pager` | receiver, lowest consumption |
| `pager_debug` | as above, with messages via UART (PA2, 115200 baud) |
| `bootloader` | starts the firmware and installs images received over the air |
| `test` | logic tests on the computer: `pio test -e test` |

Pins are in `include/pins.h` (as in the schematic), all adjustable values in `include/config.h`.
The texts on the display are German; build with `-DHB_LANG_EN` for English.

## First flash (ST-LINK on the SWD pads J3)

    pio run -e bootloader -t upload
    pio run -e pager -t upload

Without an ST-LINK, a blank chip can also be flashed through the bootloader in ROM (ST AN2606, Rev 71, table 215):
it listens on USART2, PA2 = TX and PA3 = RX, the pads TP1 and TP2, with 8 data bits and even parity, and starts by
itself while the flash is empty. Once a program is in the flash it only starts with BOOT0 high, and R7 holds BOOT0
low without a pad to override it. It also answers on USART1 (PA9/PA10) and as SPI slave on SPI1 (PA4 to PA7, the
display pins) and SPI2 (PB12 to PB15).

The firmware does not start at the beginning of the flash (layout in `include/layout.h`), so it does not run without
the bootloader.

Then give the receiver its call sign, the contact text for the Contact button and the update key of the network:

    python3 tools/make_settings.py --new-key          # once per network, creates network.key
    python3 tools/make_settings.py DL1XYZ "Max Mustermann" "Tel. 030 1234567"
    STM32_Programmer_CLI -c port=SWD -w settings.bin 0x0803F000

These settings live in their own flash area. A firmware update does not touch them, and they are never part of a
firmware image. Without settings the receiver shows "nicht eingerichtet" and reacts to no call.

## What the firmware does

- **Search:** after power-on it listens for up to 5 minutes until it hears a beacon. If there is none, it searches
  for 65 s once an hour.
- **Receive window:** once synchronised it sleeps in Stop 2 and opens the radio shortly before the next beacon of its
  transmitter is due.
- **Transmitter lost:** for 10 hours the receiver keeps the minute raster. The window grows by 4 ms for every minute
  without a beacon; it listens every minute for the first 10 minutes, every 5 minutes up to one hour, then every
  10 minutes. After 10 hours it searches a whole minute once an hour. By calculation (4.8 mA while receiving) the
  10-minute stage draws 5 uA at its start and 40 uA at its end, the hourly search about 90 uA. The 4 ms per minute
  are an estimate of the drift, not a measurement.
- **Announced frames:** if the beacon announces a call, a broadcast or firmware, the receiver keeps listening until the
  channel has been quiet for 1.5 s.
- **Call:** if the target is its own call sign, it beeps and shows the call. The same caller is ignored for 5 minutes,
  because the transmitter repeats calls instead of waiting for a receipt.
- **Broadcast:** the list of call signs heard last is kept and shown with the next call. It does not refresh the display.
- **Contact button:** toggles between the owner's contact data and the last call.
- **LED:** a 2 ms flash every 10 s.

## Air interface

434.900 MHz, SF9, 125 kHz, CR 4/5, 8 preamble symbols, CRC-16 of the LoRa PHY, as described on hambird.de. The net ID
is the LoRa sync word (default `0x2B`). Payload:

| Frame | Bytes |
|---|---|
| all | type << 4 \| protocol version (0), sender ID << 4 \| time slot |
| beacon (1) | UTC minute (4, minutes since 1970-01-01), announce (1) |
| call (2) | target (6), source (6), call signs packed base-38 |
| broadcast (3) | count (1), 1 to 16 call signs (6 each) |
| firmware start (4) | size (4), CRC-32 (4), version (2), variant (1), fragment size (1), tag (16) |
| firmware data (5) | transfer ID (2), fragment index (2), up to 96 bytes |
| call sign (6) | call sign of the transmitter's station (6), packed base-38 |

The website does not define the bits of the announce byte or the contents of the UTC field. This firmware assumes:
bit 0 = a call follows, bit 1 = a broadcast follows, bit 2 = firmware frames follow; the beacon is the first frame of
its time slot. The call sign frame is the transmitter naming its station, at least every ten minutes; it is not
announced and comes last in the slot, so the receiver need not wait for it and ignores it. The transmitter software has to match, or these definitions have to be changed here
(`lib/protocol`).

## Display

1.54" panel with 200 × 200 pixels in black, white, red and yellow. The driver (`src/epd.cpp`) follows the command
sequence for the Good Display GDEM0154F51H (controller JD79660) as used in GxEPD2. **Check that your panel uses this
controller**; other four-colour panels need a different sequence. The panel is powered only while it refreshes.
A refresh of such a panel takes around 20 s.

`tools/preview.cpp` draws the screens on the computer.

## Firmware update over the air

The mechanism comes from cybersnip, where the device asks a LoRaWAN server for one fragment at a time. A HamBird
receiver cannot transmit, so here the transmitter sends all fragments as a carousel:

1. The transmitter sets bit 2 of the announce byte and sends `START` and a few data frames behind the beacon.
2. The receiver erases the download area on the first `START` and stores every fragment it has not yet got. Lost
   fragments are picked up in a later round.
3. When the image is complete, the receiver checks the CRC-32 and the tag (HMAC-SHA-256 over header and image with
   the update key). Only then does it mark the image and restart.
4. The bootloader checks the CRC-32 again, copies the image over the firmware and starts it. If the power fails while
   copying, the copy is repeated at the next start.

       pio run -e pager
       python3 tools/ota_frames.py info   .pio/build/pager/firmware.bin --version 2
       python3 tools/ota_frames.py frames .pio/build/pager/firmware.bin --version 2 > frames.txt

`--version` must be the `FW_VERSION` of the image. `frames` prints one frame per line for the transmitter.

Limits:

- The image is sent unencrypted, as amateur radio requires. The tag only proves that it comes from someone who has
  the update key. All receivers of a network share that key, and it can be read from a receiver over SWD unless the
  read protection is on. A public-key signature would be the better solution and is not implemented.
- The receiver accepts only a higher version than the running one and only its own hardware variant.
- There is no automatic return to the previous firmware. An image that is accepted but does not work has to be
  replaced over SWD.
- Size: at most 116 KB. The current firmware is about 58 KB: 611 fragments, 5.6 minutes on air per round.
- Receiving draws about 5 mA for as long as the frames last, far more than a CR2032 likes. Below 2.6 V the receiver
  ignores firmware frames. How a coin cell copes with a whole transfer has not been measured.
- A reset during a transfer discards what has arrived.
- The transmitter side does not exist yet; `tools/ota_frames.py` only produces the frames.

## To be checked on hardware

1. Start of the 32.768 kHz crystal and of the 32 MHz crystal (trim its load capacitors, check the frequency error), radio initialisation
2. Sleep current (target: about 2 µA) and receive current
3. Timing of the receive window against a real transmitter; the guard times in `config.h` are estimates
4. Display: controller type, refresh, current during refresh, image retention with the supply switched off
5. Piezo volume, LED, button wake-up
6. Bootloader: start of the firmware; update over the air including a power failure while copying

There is no watchdog: it would have to wake the device during sleep unless the option byte `IWDG_STOP` is cleared.

## License

[MIT License](LICENSE). The 5 × 7 font in `lib/gfx/font5x7.h` comes from the Adafruit GFX Library
([BSD license](lib/gfx/FONT-LICENSE.txt)).
