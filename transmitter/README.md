# HamBird transmitter unit: firmware

The firmware of the transmitter unit drawn in
[hardware/kicad/hambird-transmitter-pico](../hardware/kicad/hambird-transmitter-pico): one program in C for the
Raspberry Pi Pico 2 W. The HamBird server calls the unit over Wi-Fi
([docs/transmitter-api.md](../docs/transmitter-api.md)) and tells it what to send; the unit keeps the minute
and its time slot itself, builds beacon, calls and broadcast, keys the power amplifier for each frame, and
watches SWR, heat sink temperature, airtime and the contact to the server. Four LEDs show error, clock, frame
and beacon.

State: the core is tested on a desk and has run against the HamBird server there, without hardware. The
firmware for the Pico 2 W builds, but it has not run on a board yet: pins, radio bus, Wi-Fi, the clock and the
update in the flash are untried.

## Layout

| Folder | What |
|---|---|
| `core/` | Everything that does not touch hardware: frames of the air protocol, the minute's plan, the guards for SWR, temperature, airtime and lost contact, the sealed link with its WebSocket framing, the SX1268 driver, SHA-256, a JSON reader. Reaches the board only through the `hal_` functions in `core/hb.h`. |
| `pico/` | The board: pins, SPI, D/A converter, A/D inputs, LEDs, watchdog, Wi-Fi, time by SNTP, one TCP connection, settings and firmware update in the flash, a console over USB. |
| `host/` | A board that is not there, with the real clock and network: the unit on a desk. |
| `tests/` | Tests of the core. `vectors.py` takes the values to compare with from the server's own code. |

No threads and no operating system: `hb_unit_step()` is called for ever and does what is due. It stays in a
slot from 400 ms before it until its last frame is out; the network runs on in the background meanwhile.
The time comes from a time server (SNTP) at the start and every hour; without a clock that is set nothing is sent.

## Building

Tests and the unit for a desk need a C compiler and Python 3:

    make test
    make host
    build/hambird-unit-host 8461 <key> [SWR] [temperature]

The last line runs the unit without hardware; in the dashboard its address is then `127.0.0.1`. An SWR or a
temperature above the limit shows the guards at work.

The firmware for the Pico 2 W needs the Pico SDK (tried with 2.3.1) and arm-none-eabi-gcc:

    export PICO_SDK_PATH=~/pico-sdk
    cmake -S . -B build/pico -DCMAKE_BUILD_TYPE=Release
    cmake --build build/pico

This gives `build/pico/hambird-unit-pico2_w.uf2`, which goes onto the board over USB the first time (hold
BOOTSEL while plugging in, copy the file to the drive that appears), and `hambird-unit-pico2_w.bin`, which the
server sends to a unit: put it into `/opt/hambird-server/unit-firmware/bin/` (the server's installer does that
if the file is built). The firmware is for the Pico 2 W (RP2350) only; it does not run on the first Pico W (RP2040).

## Setting up a unit

The unit's own settings are typed once over USB, in a serial terminal, and kept in the flash:

    ssid MyNetwork
    password ...
    key <the 64 hex digits the dashboard showed>
    save

`show` lists them, without password and key, and the address the unit got in the network: that address, or the
name `hambird-unit`, is entered in the dashboard. `port` (8461 unless set), `ntp`, `id` and
`cal <forward dB> <reflected dB>` are optional. Everything else comes from the dashboard over the link.

## Firmware update

The dashboard's button "Send firmware to the unit" makes the server offer the `.bin`. The unit stops
transmitting, fetches the file piece by piece over the sealed link into a part of the flash of its own and
compares its SHA-256 there. Only then it copies the running firmware aside, writes the new one over it from a
routine in RAM, and restarts. The new firmware is on trial until the server has answered it; it restarts when
that has not happened after three minutes, and at the fourth start the firmware before comes back.

Two limits. There is no separate boot loader: a firmware that fails before its first lines run cannot bring
the old one back. And if the power fails during the few seconds in which the flash is rewritten, the unit
needs a firmware over USB; that way always works, because the Pico's USB boot loader is in ROM.

The flash, from its start: the firmware (at most 640 KB; it has about 380 KB), the firmware fetched, the
firmware before, then one sector each for the update's state, the settings the server sent, and the unit's own
settings. See `pico/board.h`.
