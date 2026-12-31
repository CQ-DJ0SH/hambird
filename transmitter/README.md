# HamBird transmitter unit: firmware

The firmware of the transmitter unit drawn in
[hardware/kicad/hambird-transmitter-pico](../hardware/kicad/hambird-transmitter-pico): one program in C for the
Raspberry Pi Pico 2 W. The HamBird server calls the unit over Wi-Fi
([docs/transmitter-api.md](../docs/transmitter-api.md)) and tells it what to send; the unit keeps the minute
and its time slot itself, builds beacon, calls and broadcast, names its station's call sign at least every ten
minutes, keys the power amplifier for each frame, and
watches SWR, heat sink temperature, airtime and the contact to the server. Four LEDs show error, clock, frame
and beacon.

State: the core is tested on a desk and has run against the HamBird server there, without hardware. The
firmware for the Pico 2 W builds, but it has not run on a board yet: pins, radio bus, Wi-Fi, the clock and the
update with the boot ROM's two slots are untried.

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

This gives three files in `build/pico`. Two go onto the board over USB the first time, in this order, each by
holding BOOTSEL while plugging in and copying the file to the drive that appears: `partitions.uf2`, which
divides the flash into two slots for the firmware and a part for the settings, then
`hambird-unit-pico2_w.uf2`. The third, `hambird-unit-pico2_w.bin`, is what the server sends to a unit: put it
into `/opt/hambird-server/unit-firmware/bin/` (the server's installer does that if the file is built). The
firmware is for the Pico 2 W (RP2350) only; it does not run on the first Pico W (RP2040).

## Setting up a unit

A unit needs three things of its own: the Wi-Fi's name, its password, and the key the dashboard showed
(Settings, tab "CSS transmitter"). There are two ways to give them.

**Its own hotspot.** A unit without settings opens a Wi-Fi of its own, `HamBird-Unit-` and four characters, and
the beacon LED blinks slowly. Join it with a phone: the page for the settings opens by itself, as the sign-in page of a public Wi-Fi does
(if not, open `http://192.168.4.1/`). Fill in the three fields and save: the unit restarts and joins the Wi-Fi named. The hotspot has a password of ten characters, made from the
board's serial number; `show` on the console prints it, so it can go onto a label before a unit is handed on.
A unit that has settings opens the hotspot only when the set-up button (SW2, at GP6) is held while it starts,
and goes back to work after ten minutes if nobody saves. The amplifier stays off while the hotspot is up, and
the page never shows what is stored.

**The console over USB**, a serial terminal at any speed:

    ssid MyNetwork
    password ...
    key <the 64 hex digits the dashboard showed>
    save

`show` lists the settings, without password and key, and the address the unit got in the network: that address,
or the name `hambird-unit`, is entered in the dashboard. `port` (8461 unless set), `ntp`, `id` and
`cal <forward dB> <reflected dB>` are optional and set here only. Everything else comes from the dashboard over
the link.

The page and the reading of its form are tested on a desk (`build/hambird-unit-host setup 8080` shows the page
at `http://127.0.0.1:8080/`); the hotspot itself, its hand-out of addresses and whether a phone opens the page by
itself have not been tried on a board.

## Firmware update

The dashboard's button "Send firmware to the unit" makes the server offer the `.bin`. The unit stops
transmitting, fetches the file piece by piece over the sealed link into the slot that does not run, and compares
its SHA-256 there. The running firmware is not touched, so a power failure during an update costs nothing. Then
the boot ROM of the RP2350 starts the new firmware on trial ("try before you buy"): it stays only when it tells
the boot ROM so, and it does that when the server has answered it. Any restart before that brings the firmware
before back: a fault, the watchdog, or the unit itself after three minutes without the server. Among two
firmwares that both stay, the boot ROM takes the higher version; a.b.c counts as (100 a + b).c.

Limits. All of this is written from the SDK's description of the boot ROM and has not run on a board; to be
tried there first is that the trial lasts as long as the firmware feeds the watchdog, since the boot ROM starts
a trial with a watchdog of about 17 seconds. An update needs the partition table: a board that got only the
firmware over USB runs, but refuses updates. The way over USB always works, because the boot loader is in ROM.

The flash: the table of partitions, slot A and slot B of 1 MB each (the firmware has about 380 KB), and at the
end one sector each for the update's note, the settings the server sent, and the unit's own settings. See `pico/board.h`.
