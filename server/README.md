# HamBird server

Follows the call sign recognition of [tmv71-remote](https://github.com/CQ-DJ0SH/tmv71-remote), infers calls
and the list of stations heard, and shows both on a dashboard. It is a separate service: it only reads the
WebSocket `/ws/callsign` of tmv71-remote and changes nothing there. With a radio module on the machine it is
the transmitter as well (see "CSS transmitter"); without one, or with it switched off, it transmits nothing.

![The dashboard: timeline, calls, stations heard, recognitions, subscribers and the CSS transmitter](screenshots/dashboard.png)

*The dashboard, in German, with made-up stations.*

Status: first version. The logic has unit tests and the dashboard was tried with simulated recognitions;
the link to a running tmv71-remote was checked, but no real call has been observed yet.

## What it does

- **Stations heard:** every valid call sign is counted; the 16 heard last are what a HamBird broadcast frame carries.
- **Calls:** tmv71-remote reports single call signs, not "A calls B". A call is inferred from two different
  call signs within 20 s when at least one is a subscriber. If exactly one is a subscriber, it is the target;
  if both are, the one spoken first is. The same pair is not reported again for 5 minutes. This is a
  heuristic: an ordinary over that names a subscriber and another station also counts as a call.
- **Frames:** for every call and for the list, the dashboard shows the frame as the transmitter would send it
  (same layout as `firmware/lib/protocol`).
- **Subscribers:** the call signs to page. They register in the app; the dashboard lists them and can delete
  one. Without a hub, `POST /api/subscribers` adds a call sign by hand (kept in `data/subscribers.json`).
- **How long it is kept:** recognitions and calls, with call signs and names, for 7 days (`recognitions.jsonl`,
  `calls.jsonl`); the time can be set from 1 to 365 days in the privacy settings of the dashboard, and a
  shorter one deletes at once what is older. The timeline has its own store, `timeline.json`: only the number
  of recognitions and calls in each hour, for a year, so its long ranges outlive the lists without keeping
  who was heard.
- **Moving the timeline:** the range can be moved back in time: by dragging it, sideways on a trackpad (or the wheel
  with shift), or with the arrows to its left and right; "Now" returns to the clock. The marks go back as far as the
  recognitions are kept, the counts a year. Under the marks stand the call signs recognised, as many as fit side by side. Every call sign has its own colour, the
  one of its avatar in the apps; subscribers are orange. The level is green, yellow around −15 dB and red towards full scale.
  Fine values of carrier and level are kept for a day; further back a short range shows those of the whole hour.
- **Carrier and audio level:** the timeline also shows when the squelch was open and how loud the audio was.
  The server asks tmv71-remote every 2 s (`/api/status`, `/api/audio/status`, reading only); with the sound
  input it takes both from the level it listens to. Only numbers are kept (`channel.json`): per 10 s for a day,
  per hour for a year.
- **Clearing a list:** the lists of calls, stations heard and recognitions each have a button that empties
  them after asking. Calls and recognitions are deleted on disk as well; the counts per hour of the timeline stay; calls the hub
  already holds for the apps stay there until it drops them after 24 hours.

## Run

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    HAMBIRD_TMV71_WS=wss://127.0.0.1:8443/ws/callsign?client=hambird .venv/bin/uvicorn hambird_server.app:app --host 0.0.0.0 --port 8460

Then open `http://<host>:8460/`. Settings are environment variables, see `hambird_server/app.py`;
`HAMBIRD_SIMULATE=1` adds a field to the dashboard that feeds test recognitions.

To install it as a service, run the installer from a checkout on the machine next to the radio:

    sudo server/deploy/install.sh

It puts the server into `/opt/hambird-server` with the systemd unit `deploy/hambird-server.service`, keeps
its data in `/var/lib/hambird-server` and can be run again to update. `--help` lists its options.

Tests: `PYTHONPATH=. .venv/bin/python -m unittest tests/test_logic.py`

## Without tmv71-remote: stand-alone recognition

For installations without tmv71-remote the server can recognise the call signs itself. The audio of any
receiver (speaker or line output) goes into a sound input of the machine; `arecord` delivers it, the speech
model Vosk recognises the spelling words, and `hambird_server/spelling.py` turns them into call signs with the
same tables and method as tmv71-remote. Everything runs on the machine, nothing is sent to a speech service.

    sudo server/deploy/install.sh --audio plughw:1,0 --frequency 439.425 --callsigns callsigns.txt

installs `vosk`, fetches the small German model (about 50 MB) and sets `HAMBIRD_SOURCE=audio` with the device.
Once that is installed, the source of the recognition, the sound input and the frequency can also be
switched in the dashboard under Settings.
`arecord -L` lists the devices. The settings are in the head of `hambird_server/app.py`:

- `HAMBIRD_AUDIO_SQUELCH` (default -45 dB): below this level nothing is fed to the recognition, and an
  utterance ends when the level drops. Set the input level so that speech is well above the noise; `off`
  feeds everything, for a receiver whose own squelch mutes the output.
- `HAMBIRD_FREQUENCY`: the frequency the receiver is on, since there is no radio to ask; the table of
  repeaters in the dashboard names the repeater from it.
- `HAMBIRD_CALLSIGNS`: a register (call sign, tab, name per line). With it only call signs in it count and
  the caller's name is known; without it every read that has the shape of a call sign counts.
- `--region us` uses the English model with the American spelling words and call signs.

Not part of it, compared with tmv71-remote: de-emphasis for discriminator audio (use the speaker output),
speaker recognition and the control of the radio. The small model needs about 300 MB of memory and a
Raspberry Pi 3 or better.

## Register of call signs

Only call signs in the register of the Bundesnetzagentur count as recognised, and it gives the caller's
name. Next to tmv71-remote the server reads that program's list. A server of its own loads it itself:
Settings → Connections → "Load the list from the Bundesnetzagentur" fetches the PDF, reads it in a process
of its own (about five minutes on a Raspberry Pi 4) and keeps call sign, class and name in
`rufzeichenliste.txt` in the data directory; the PDF with the addresses is deleted. A list loaded this way
goes before tmv71-remote's. The server fetches it only on that request, never by itself.
`python -m hambird_server.register <url or file.pdf> <cache.txt>` does the same by hand.

**United States:** Settings → Connections has "Country of the call signs". With "USA (FCC)" the register is
the FCC's: the button fetches the weekly complete dump of the amateur service (`l_amat.zip`, nearly 200 MB),
reads the active licences in a few seconds and keeps call sign, operator class and name in `fcc-amateur.txt`;
the zip with the addresses is deleted. Next to tmv71-remote the server reads that program's FCC list. The
names of some 750,000 licences take about 150 MB of memory. With the sound input the country also decides
the spelling words and the speech model (`--region us` installs the English one). By hand:
`python -m hambird_server.register <url or l_amat.zip> <cache.txt> us`.

**Language:** the dashboard is in English and German; the flag in the title bar switches, and `?lang=en` or
`?lang=de` in the address forces one.

The Privacy tab has one switch, off by default: whether the whole name from the register goes to the hub
and the apps, or the first name only. The hub has no register of its own: it asks this server whether a
call sign somebody registers exists, and every name it shows comes from here.

The settings also have a Hardware tab (machine, load, temperature, memory, disk) and an Info tab with the
version and the source.

## CSS transmitter

With an SX1262 or SX1268 module on the Pi's SPI bus the server is the HamBird transmitter as well: it sends the
frames of the [protocol on hambird.de](https://hambird.de/#protokoll), in addition to reporting to the hub and
the apps. The modulation is chirp spread spectrum (CSS), which the chip calls LoRa; the protocol on top is
HamBird's own, not LoRaWAN or a mesh protocol, and the code keeps the chip's word in its names (`lora.py`,
`/api/lora`).

- **Beacon** at the start of the station's time slot in every minute, with the UTC minute and the announce
  byte (bit 0: a call follows, bit 1: a broadcast follows).
- **Calls** right behind the beacon, repeated in the following minutes (three by default), because a receiver
  cannot acknowledge.
- **Broadcast** with the stations heard last, every ten minutes by default.
- **Call sign** of the station whose transmitter this is, in a frame of its own (type 6) with the first beacon
  and then at least every ten minutes; it is set under Settings, tab "CSS transmitter", and shown in the
  dashboard's title bar. Without it nothing is transmitted.
- **Listening** between the frames can be switched on: frames of other transmitters are then shown with level
  and signal-to-noise ratio, and the noise level of the channel is measured. It is off by default, because
  transmitting does not need it, and the dashboard then leaves out everything about reception.

The dashboard has a section for it: chip and state, frequency and modulation, the next and the last beacon and
how exactly it started, airtime of the last hour against the limit that is set, counters, the calls that wait,
three graphs (the running minute with its 16 slots, airtime per minute by kind of frame, the noise level of half an hour),
and the last 60 frames sent and received with their bytes. A test call can be put on the air from there.

### A transmitter unit of its own

Instead of the radio chip on this machine, a unit of its own can do the sending: a Raspberry Pi Pico 2 W with radio
chip, power amplifier and SWR bridge ([hardware](../hardware/kicad/README.md), [firmware](../transmitter/README.md)).
Under Settings, tab "CSS transmitter", choose the radio module "Transmitter unit over Wi-Fi (remote API)", enter
the unit's address (IP address or name, port 8461 unless another is named) and create a key, or type in the one
the unit has. The server then calls the unit and tries again every ten seconds while it does not answer. It
sends settings, calls and the list of stations heard; the unit keeps the minute itself and reports every frame
with forward power and SWR, and its temperature. The dashboard shows it in the same section. The power
amplifier level, the SWR and temperature limits and the time after which a unit without contact stops are set
in the same tab, and so is the button that sends the unit a new firmware (the file built from `transmitter`,
in `/opt/hambird-server/unit-firmware/bin`). The key is kept in `HAMBIRD_DATA/transmitter.key` and is shown
only once, when it is made. What goes over
the link: [docs/transmitter-api.md](../docs/transmitter-api.md). Tried with the firmware on a simulated board
only; no unit has been built yet.

Everything is set under Settings, tab "CSS transmitter": on and off, sending, beacon, listening, frequency, power,
spreading factor, bandwidth, coding rate, preamble, net ID, sender ID, time slot, repeats, broadcast interval,
the airtime limit, and the pins of the module. The values are kept in `lora.json` in the data directory. It
is off until switched on.

- **Hardware:** an SX1262 or SX1268 on spidev, driven by `hambird_server/sx1262.py` without any extra package.
  The pins are preset for the Waveshare SX1262 LoRa HAT (SPI 0.0, chip select 21, reset 18, busy 20, TXEN 13,
  RXEN 12, no TCXO). Install with `--lora`, which lets the service use the SPI bus and the GPIO lines, and stop
  any other program that uses the module.
- **Frequency:** the protocol's frequency is 434.900 MHz. The default here is 869.525 MHz, for tests with an
  868 MHz module, and the dashboard says so as long as the two differ: receivers on 434.900 MHz do not hear such
  a transmitter. An 868 MHz module cannot be used on 70 cm.
- **Your responsibility:** the server sends exactly what is set. Frequency, power and airtime have to fit your
  licence and the band; in 869.40 to 869.65 MHz, for example, at most 10 % airtime and 500 mW ERP. The airtime
  limit holds frames back once the last hour has used it up.
- **Time:** the beacon carries the system time. The dashboard warns if the clock does not follow a time server.
- **Not built yet:** firmware updates over the air (frame types 4 and 5) are received and shown, not sent.

## Security

LAN only. There is no authentication, and anyone who reaches the port can edit the subscriber list and the
addresses the server connects to, and switch the CSS transmitter on or change its frequency and power. Do not expose it to the internet. The station key can be set and cleared
in the dashboard, but it is never sent to a browser.

## Link to the public hub

The address of tmv71-remote, the address of the hub and the station key are entered in the dashboard under
Settings (the gear); they are saved in `connection.json` in the data directory, readable by the service only,
and the server connects anew at once. The environment variables give the values to start with.

With `HAMBIRD_HUB_WS=wss://svr.hambird.de/ws/station` and `HAMBIRD_HUB_KEY` set, the server also reports its
state, the stations heard and the calls to the [HamBird hub](../hub), and takes the call signs registered
through the app as subscribers. The connection goes outwards;
nothing has to be opened in the local network.

## License

[MIT License](LICENSE).
