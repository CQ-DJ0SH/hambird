# HamBird

**Homepage: [hambird.de](https://hambird.de)** (German) · [hambird.de/en](https://hambird.de/en/) (English)

**A ham radio pager on the key ring.** HamBird is a paging system for amateur radio in the 70 cm band. Instead of
POCSAG it uses chirp spread spectrum (CSS, as known from LoRa) on 434.900 MHz: a transmitter listens to a repeater,
recognises call signs by speech recognition and pages the matching receiver. The receiver is a single chip with an
e-ink display and is meant to run for months on one CR2032 cell.

> **Draft.** Nothing in this repository has been built. The schematics have not been laid out or checked on hardware,
> and the firmware has never run on a device: it compiles and its logic is tested on the computer. Component values,
> protocol and firmware are proposals for discussion. Build at your own risk.

| Receiver | Transmitter |
|---|---|
| [<img src="hardware/hambird-receiver-schematic.svg" width="420" alt="Schematic of the receiver">](hardware/hambird-receiver-schematic.svg) | [<img src="hardware/hambird-transmitter-schematic.svg" width="420" alt="Schematic of the transmitter">](hardware/hambird-transmitter-schematic.svg) |

## Overview

- Receiver: STM32WLE5CC (MCU with sub-GHz radio), receive only, 1.54" four-colour e-ink, piezo, blue LED, Contact
  button, CR2032, chip antenna, receive path as in the ST reference design
- Transmitter: Raspberry Pi, SX1268 module, RA60H3847M1 power amplifier module, low-pass and cavity band-pass
- Air interface: 434.900 MHz, SF9, 125 kHz, one beacon per minute as time signal, calls and broadcasts announced
  by the beacon, no return channel

| Folder | Contents |
|---|---|
| [hardware](hardware) | Schematics as SVG in German and English, and the Python scripts that draw them |
| [hardware/kicad](hardware/kicad) | The same circuits as KiCad projects: [receiver (PDF)](hardware/kicad/hambird-receiver/hambird-receiver.pdf), [transmitter (PDF)](hardware/kicad/hambird-transmitter/hambird-transmitter.pdf); schematics only, no layout yet |
| [firmware](firmware) | Receiver firmware as a PlatformIO project with [instructions](firmware/README.md): radio, e-ink, bootloader, firmware update over the air |
| [server](server) | HamBird server with dashboard: follows the call sign recognition of [tmv71-remote](https://github.com/CQ-DJ0SH/tmv71-remote) and derives calls and the list of stations heard |
| [hub](hub) | Public side on svr.hambird.de: the station reports to it, the app registers there, the website reads status and counts |
| [app](app) | Apps for Android and iPhone: register a call sign at the hub and notify of calls |
| [docs/manual](docs/manual) | The manual as PDF, with its source |

## Manual

The manual explains the app for its users and how to run a station of your own:
[English (PDF)](docs/manual/hambird-manual-en.pdf) · [Deutsch (PDF)](docs/manual/hambird-handbuch-de.pdf)

## App

Without the hardware a phone stands in for the pager: the [app](app) registers your call sign at `svr.hambird.de` and
tells you when it is called on the repeater. The Android app is on the [releases page](https://github.com/CQ-DJ0SH/hambird/releases);
the iPhone app is prepared as an Xcode project.

> **Your own app needs its own certificate.** The `app_cert.p12` in this repository belongs to the HamBird app
> and to `svr.hambird.de`. If you publish an app of your own from this code, or run a hub of your own, do not
> ship this file: make your own authority and certificate as described in [the hub's README](hub/README.md#the-certificate-of-the-app)
> and put your `app_cert.p12` in its place.

| Android: calls | Android: heard | Android: stations | Android: info | iPhone: calls | iPhone: stations | iPhone: info |
|---|---|---|---|---|---|---|
| <img src="app/screenshots/android-calls.png" width="130" alt="Android app: calls for the own call sign, by day"> | <img src="app/screenshots/android-heard.png" width="130" alt="Android app: call signs heard, with counts"> | <img src="app/screenshots/android-stations.png" width="130" alt="Android app: the lists notify when heard and silent"> | <img src="app/screenshots/android-info.png" width="130" alt="Android app: info page"> | <img src="app/screenshots/ios-calls.png" width="130" alt="iPhone app: calls for the own call sign, by day"> | <img src="app/screenshots/ios-stations.png" width="130" alt="iPhone app: the lists notify when heard and silent"> | <img src="app/screenshots/ios-info.png" width="130" alt="iPhone app: info page"> |

The schematics are regenerated with `python3 schematic_receiver.py` and `python3 schematic_transmitter.py` in
`hardware`. `schematic_receiver_samr34.py` is the earlier receiver draft with a Microchip SAMR34.

## License

| Part | License |
|---|---|
| [hardware](hardware) | [CERN-OHL-P v2](hardware/LICENSE) |
| [firmware](firmware) | [MIT License](firmware/LICENSE) |
| [server](server) | [MIT License](server/LICENSE) |
| [hub](hub) | [MIT License](hub/LICENSE) |
| [app](app) | [MIT License](app/LICENSE) |

The HamBird name and logo and the certificate of the app for `svr.hambird.de` are not part of these licenses:
an app or hub of your own needs its own name and its [own certificate](hub/README.md#the-certificate-of-the-app).

73 de DJ0SH
