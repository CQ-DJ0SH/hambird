# Transmitter unit: the link to the HamBird server

Draft, version 0.1. Nothing of this is built yet: it describes how the transmitter unit with the Raspberry Pi
Pico W ([schematic](../hardware/kicad/hambird-transmitter-pico/hambird-transmitter-pico.pdf)) and the HamBird
server with its dashboard are meant to work together over Wi-Fi.

## Who does what

- **The server** decides what is sent: it recognises the calls, keeps the list of stations heard and holds the
  settings. Its dashboard shows the unit and sets it up.
- **The unit** decides when: it keeps the minute and its time slot itself, builds the beacon, and puts beacon,
  calls and broadcast on the air. A frame is never triggered over Wi-Fi, because the delay of a wireless
  network is longer than the timing of a frame allows.
- **Time:** the unit takes it from a time server (NTP), by default from the HamBird server's machine. Without a
  clock that is set it does not transmit.

## Connection

The unit opens a WebSocket to the server, `ws://<server>:8460/ws/transmitter`, and keeps it open; after a loss it
tries again every 10 seconds. The unit itself has no open port. Messages are JSON objects with a field `t`.

**Key:** server and unit share a key of 32 random bytes, entered once on both sides. The server opens with
`{"t": "challenge", "nonce": "<hex>"}`; the unit answers with `{"t": "hello", ...}` that carries
`"mac": HMAC-SHA256(key, nonce + unit id)`. Every later message of both sides carries a counter `n` that only
grows and `mac` = HMAC-SHA256 over the session nonce, `n` and the message. A message with a wrong `mac` or an old
`n` closes the connection. This keeps somebody else in the network from keying the transmitter; it does not hide
what is said, and it does not have to.

## Server to unit

| `t` | Fields | Meaning |
|---|---|---|
| `config` | `enabled`, `frequency` (Hz), `sf`, `bw`, `cr`, `preamble`, `net_id`, `sender`, `slot`, `beacon`, `call_repeats`, `broadcast_min`, `duty_limit` (% per hour), `drive_dbm` (SX1268, -9 to 22), `pa_level` (0 to 4095, the D/A converter), `swr_limit` (e.g. 2.5), `temp_limit` (°C), `lost_contact_s` | All settings at once. Sent after `hello` and after every change. The unit keeps them in flash and uses them after a restart until the server sends new ones. |
| `call` | `target`, `source`, `repeats` | A call to send in the next slots. |
| `heard` | `calls` (up to 16) | The stations heard last, for the broadcast frame. |
| `stop` | | Stop transmitting at once and stay off until the next `config` with `enabled`. |
| `ota` | `version`, `url`, `size`, `sha256` | A firmware to fetch, see below. |

## Unit to server

| `t` | Fields | Meaning |
|---|---|---|
| `hello` | `id`, `board`, `firmware`, `reset` (reason of the last restart), `mac` | First message. |
| `status` | `state` (`off`, `starting`, `ready`, `fault`), `fault`, `clock_synced`, `next`, `last_beacon`, `late_ms`, `fwd_w`, `rev_w`, `swr`, `temp_c`, `pa_level`, `queue`, `counts`, `airtime_hour`, `wifi_dbm`, `uptime` | Every 10 seconds and after every change of state. `fwd_w`, `rev_w` and `swr` are those of the last frame. |
| `frame` | `ts`, `kind`, `hex`, `airtime`, `fwd_w`, `swr` | After every frame sent: what went out and what the bridge measured meanwhile. |
| `ota` | `state` (`fetching`, `checked`, `restarting`, `failed`), `detail` | Progress of a firmware update. |

The names follow the server's own transmitter (`/api/lora`, `lora.py`), so the dashboard shows either one in the
same section; power, SWR and temperature are added for the unit.

## One frame

1. `PA_INHIBIT` low, D/A converter to `pa_level`, 10 ms for the gate voltage to settle.
2. The SX1268 transmits. Meanwhile the unit reads forward and reflected power several times and keeps the
   largest values.
3. D/A converter to 0, `PA_INHIBIT` released: the PA is off between frames.

## What the unit does by itself

- **SWR above the limit:** the next frame goes out at half the level. If it is still above, the unit stops
  (`fault: "swr"`) until the server sends `config` again.
- **Heat sink above the limit:** no frames until it is 10 °C below (`fault: "temperature"`).
- **Airtime limit reached:** frames are held back, the beacon first in line when there is room again.
- **Contact to the server lost:** the unit goes on with the beacon for `lost_contact_s` (300 by default), then
  stops. Calls that wait are dropped after their repeats. An unattended transmitter that nobody can reach must
  not go on for ever.
- **Radio chip does not answer, or the clock is not set:** no frames (`fault: "radio"`, `"clock"`).
- **Watchdog:** a firmware that hangs is restarted; the hardware holds the PA off meanwhile (Q1 in the schematic).

## The four LEDs

| LED | On | Flashing |
|---|---|---|
| Error (red) | a fault holds the transmitter | no Wi-Fi or no server |
| Sync (green) | the clock is set and the server is connected | waiting for the time |
| TX (yellow) | while a frame goes out | |
| Beacon (blue) | | once with every beacon |

## Firmware over Wi-Fi

Meant for the Pico 2 W, whose boot ROM knows two firmware slots (A/B) and takes a new one on trial.

1. The server sends `ota` with the address of the image on the server itself, its size and its SHA-256. The
   message is covered by the session's `mac` like every other.
2. The unit stops transmitting, fetches the image into the slot not in use and compares the SHA-256.
3. It restarts into the new slot on trial. Only when the new firmware has reached the server again and exchanged
   a `status` does it confirm the slot. Without that the boot ROM returns to the old firmware at the next restart.
4. The reset button and the USB socket stay the way back if both slots fail.

On a Pico W of the first generation the same is possible with a small bootloader of its own, at the price of
half the flash.

## Open points

- Calibration of the detectors (dBm at the coupler to watts at the socket) and where it is kept.
- Whether the server should also be able to reach the unit when the unit cannot reach the server.
- Listening between frames (RXEN is wired) is not part of this draft.
