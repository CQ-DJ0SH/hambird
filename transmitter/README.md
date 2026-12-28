# HamBird transmitter unit: firmware for the Raspberry Pi Pico W

Firmware in MicroPython for the transmitter unit drawn in
[hardware/kicad/hambird-transmitter-pico](../hardware/kicad/hambird-transmitter-pico/hambird-transmitter-pico.pdf):
a Pico W or Pico 2 W with an SX1268 module, a power amplifier whose gate voltage comes from a D/A converter, and
an SWR bridge. The HamBird server controls it over Wi-Fi; how the two talk is in
[docs/transmitter-api.md](../docs/transmitter-api.md).

**State: written and tried against the server with a simulated board. It has not run on a Pico and has never
keyed a transmitter.** The hardware is a draft that has not been built either. Expect to debug both.

## What it does

- Keeps the minute by itself: the clock is set over Wi-Fi from a time server (SNTP) at the start and every hour,
  and runs on the Pico's crystal in between. Without a set clock it does not transmit.
- Sends the beacon in its time slot every minute, then the calls that wait and, when due, the broadcast.
- Keys the amplifier for each frame only: inhibit released, D/A converter to the level set, 10 ms, frame, off.
- Reads forward and reflected power during every frame and the heat sink's temperature, and reports them.
- Stops by itself: SWR above the limit (first half the level, then off), heat sink too hot, airtime limit
  reached, no contact to the server for five minutes, radio chip silent, clock not set.
- Four LEDs: error, sync, TX, beacon. A watchdog restarts a firmware that hangs.
- Keeps the server's settings in its flash and goes on with them after a restart.

- Takes a new firmware over Wi-Fi when the dashboard sends it: the files of the folder `hambird` are fetched
  over the sealed link, checked by SHA-256 and put in place; a firmware that does not reach the server again
  is replaced by the one before it at the fourth start.

Not in this version: listening between frames. MicroPython itself is renewed over USB.

The same unit in C, without MicroPython, is in [c/](c/): one program, built with the Pico SDK.

## Files

| File | |
|---|---|
| `main.py`, `bootcheck.py` | Start, and the way back from a firmware that does not work. Never replaced over Wi-Fi. |
| `hambird/start.py` | Reads `config.py` and runs the unit. |
| `config.example.py` | Wi-Fi, server address, key. Copy to `config.py`. |
| `hambird/unit.py` | The logic: slots, frames, guards, the talk with the server. No hardware in it. |
| `hambird/board.py` | The hardware: pins, radio bus, D/A converter, detectors, NTC, LEDs, Wi-Fi, time. |
| `hambird/sx126x.py` | The radio chip. |
| `hambird/link.py` | WebSocket client and the sealed envelope (HMAC-SHA256). |
| `hambird/protocol.py` | The frames of the air protocol. |
| `hambird/sim.py`, `tools/simulate.py` | A board that is not there, to run the unit on a desk. |

## Installing

1. Put MicroPython for the Pico W (or Pico 2 W) on the board.
2. In the dashboard: Settings, tab "CSS transmitter", radio module "Transmitter unit over Wi-Fi", "Create new
   key". The key is shown once.
3. Copy `config.example.py` to `config.py` and fill in Wi-Fi, the server's address as the dashboard shows it,
   and the key. `config.py` holds a password and the key: it stays on the unit and out of any repository.
4. Copy `main.py`, `bootcheck.py`, `config.py` and the folder `hambird` (without `sim.py`) to the board, for example with
   `mpremote cp -r`.
5. Leave the power amplifier level at 0 in the dashboard until the unit is on a dummy load and the detectors
   are calibrated (`CAL_FWD_DB`, `CAL_REV_DB`: the attenuation from the socket to each detector).

## On a desk, without hardware

    python3 -m unittest discover -s tests
    python3 tools/simulate.py ws://127.0.0.1:8460/ws/transmitter <key> [swr] [temperature]

The second command runs the same `unit.py` against a HamBird server with made-up power and temperature;
nothing is transmitted.

Licence: MIT, as for the receiver's firmware.
