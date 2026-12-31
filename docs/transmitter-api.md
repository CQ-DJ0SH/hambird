# Transmitter unit: the link to the HamBird server

Version 0.4. How the transmitter unit with the Raspberry Pi Pico 2 W
([schematic](../hardware/kicad/hambird-transmitter-pico/hambird-transmitter-pico.pdf),
[firmware](../transmitter/README.md)) and the HamBird server with its dashboard work together over Wi-Fi.
Server and firmware implement what is written here and have been tried against each other with a simulated
board; the hardware is not built. The firmware update has been tried the same way, across the restart.

## Who does what

- **The server** decides what is sent: it recognises the calls, keeps the list of stations heard and holds the
  settings. Its dashboard shows the unit and sets it up.
- **The unit** decides when: it keeps the minute and its time slot itself, builds the beacon, and puts beacon,
  calls, broadcast and the station's call sign on the air. A frame is never triggered over Wi-Fi, because the delay of a wireless
  network is longer than the timing of a frame allows.
- **Time:** the unit takes it from a time server (SNTP), at the start and every hour; which one is set in the
  unit. Without a clock that is set it does not transmit. Times in messages are whole milliseconds since 1970.

## Connection

The server calls the unit: it opens a WebSocket to `ws://<unit>:8461/` and keeps it open; while the unit does
not answer it tries again every 10 seconds. The unit's address (IP address or name, with `:port` if it is not
8461) is entered in the dashboard. The unit announces itself in the network as `hambird-unit`, and its console
over USB shows the address it got. It takes one caller at a time. Messages are JSON objects with a field `t`.

**Key:** server and unit share a key of 32 random bytes; the dashboard makes it and shows it once, or takes one
typed in, and it is entered into the unit. Each side opens with `{"t": "challenge", "nonce": "<hex>"}` in the
clear, the unit first; the nonce of the conversation is the unit's followed by the server's. Every message after
that, the unit's `hello` first, travels in an envelope:

    {"n": 7, "body": "{\"t\":\"status\", ...}", "mac": "<hex>"}

`body` is the message as JSON text, `n` a counter of the sender that only grows, and
`mac` = HMAC-SHA256(key, "<direction>:<nonce>:<n>:<body>") with direction `u` for the unit and `s` for the
server. An envelope with a wrong `mac` or an old `n` ends the connection. A caller is the server for the unit
only from its first sealed message on, and one that has not sent it within 10 seconds is turned away. This
keeps somebody else in the network from keying the transmitter, and, because both sides add a random value, a
recorded conversation from being played to either of them again; it does not hide what is said, and it does
not have to.

## Server to unit

| `t` | Fields | Meaning |
|---|---|---|
| `config` | `enabled`, `frequency` (Hz), `sf`, `bw`, `cr`, `preamble`, `net_id`, `sender`, `slot`, `beacon`, `call_repeats`, `broadcast_min`, `duty_limit` (% per hour), `drive_dbm` (SX1268, -9 to 22), `pa_level` (0 to 4095, the D/A converter; 0: radio chip only), `swr_limit` (e.g. 2.5), `temp_limit` (°C), `lost_contact_s`, `station_call` (call sign of the station, or empty), `ident_min` (1 to 10) | All settings at once. Sent after `hello` and after every change. The unit keeps them in flash and uses them after a restart until the server sends new ones. |
| `call` | `target`, `source`, `repeats` | A call to send in the next slots. |
| `heard` | `calls` (up to 16) | The stations heard last, for the broadcast frame. |
| `stop` | | Stop transmitting at once and stay off until the next `config` with `enabled`. |
| `ack` | | Answer to every `status`. A unit that hears nothing for 45 seconds ends the call and waits for the next. |
| `ota` | `version`, `files` (each `path`, `size`, `sha256`) | A firmware to fetch, see below. |
| `ota_data` | `path`, `offset`, `data` | A piece of a firmware file the unit asked for. |

## Unit to server

| `t` | Fields | Meaning |
|---|---|---|
| `hello` | `id`, `board`, `firmware`, `reset` (reason of the last restart), `image` (only a unit with the firmware in C: the file it takes as its firmware) | First message. |
| `status` | `state` (`off`, `starting`, `ready`, `fault`, `updating`), `fault`, `clock_synced`, `next`, `last_beacon`, `last_ident`, `late_ms`, `fwd_w`, `rev_w`, `swr`, `temp_c`, `pa_level`, `queue`, `counts`, `airtime_hour`, `wifi_dbm`, `uptime` | Every 10 seconds and after every change of state. `fwd_w`, `rev_w` and `swr` are those of the last frame. |
| `frame` | `ts`, `kind`, `hex`, `airtime`, `fwd_w`, `swr` | After every frame sent: what went out and what the bridge measured meanwhile. |
| `ota` | `state` (`fetching`, `checked`, `restarting`, `done`, `failed`), `detail` | Progress of a firmware update. |
| `ota_get` | `path`, `offset` | Asks for a piece of a firmware file. |

The names follow the server's own transmitter (`/api/lora`, `lora.py`), so the dashboard shows either one in the
same section; power, SWR and temperature are added for the unit.

## One frame

1. `PA_INHIBIT` low, D/A converter to `pa_level`, 10 ms for the gate voltage to settle.
2. The SX1268 transmits. Meanwhile the unit reads forward and reflected power several times and keeps the
   largest values.
3. D/A converter to 0, `PA_INHIBIT` released: the PA is off between frames.

## What the unit does by itself

- **The station's call sign:** a transmitter has to name its station. The unit sends the call sign from
  `station_call` in a frame of its own (kind `ident`, type 6, 8 bytes: the two header bytes and the call sign in
  6 bytes) with the first beacon after it was switched on or got a new call sign, and then every `ident_min`
  minutes, ten at most, also while the server cannot be reached. The frame comes last in the slot and is not
  announced by the beacon, so no receiver stays awake for it; its airtime is set aside before the calls. Without
  a call sign the unit does not transmit (`fault: "callsign"`).
- **SWR above the limit:** the next frame goes out at half the level, and so do all after it. If it is still
  above, the unit stops (`fault: "swr"`) until the server sends `config` again. Below 0.5 W forward the bridge
  is not judged.
- **Heat sink above the limit:** no frames until it is 10 °C below (`fault: "temperature"`).
- **Airtime limit reached:** frames are held back, the beacon first in line when there is room again.
- **Contact to the server lost:** the unit goes on with the beacon for `lost_contact_s` (300 by default), then
  stops (`fault: "contact"`). Calls that wait are dropped after their repeats. An unattended transmitter that nobody can reach must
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

The firmware is one program, so one file is replaced. The unit's own settings (Wi-Fi, key, port) are in a part
of the flash that an update does not touch.

1. The unit names the file it takes in `hello` as `image`. The server looks for it in the folder `bin` of its
   unit firmware (`/opt/hambird-server/unit-firmware/bin/hambird-unit-pico2_w.bin`, or under
   `HAMBIRD_UNIT_FIRMWARE`); the version is written inside the file.
2. The dashboard's button "Send firmware to the unit" makes the server send `ota` with the version and, as the
   one entry of `files`, the path `bin/<image>`, the size and the SHA-256.
3. The unit stops transmitting (`state: "updating"`) and asks for the file piece by piece:
   `{"t": "ota_get", "path", "offset"}` is answered with `{"t": "ota_data", "path", "offset", "data"}`, up to
   1024 bytes in base64. Like every message these travel sealed, so nobody else can feed the unit code.
4. The file goes into the firmware slot that does not run, and its SHA-256 is compared there. A wrong checksum
   and nothing is changed. A firmware the unit already runs is not fetched.
5. Then the unit restarts into the new firmware; the one that ran stays in its slot as the way back.
6. The new firmware is on trial: when the server has answered its first `status`, it tells the boot ROM that it
   stays and reports `done`. Any restart before that brings the firmware before back, and the unit restarts by
   itself when it has no answer three minutes after its start.

The unit reports its progress with `ota` messages: `fetching`, `checked`, `restarting`, `done`, `failed`.
Limits of this way are named in the [firmware's README](../transmitter/README.md).

## Open points

- Calibration of the detectors (dBm at the coupler to watts at the socket) and where it is kept.
- Finding the unit by itself, without its address in the dashboard.
- Listening between frames (RXEN is wired) is not part of this draft.
