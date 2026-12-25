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
| [app](app) | Android app: registers a call sign at the hub and notifies of calls; laid out for a later iPhone version |

The schematics are regenerated with `python3 schematic_receiver.py` and `python3 schematic_transmitter.py` in
`hardware`. `schematic_receiver_samr34.py` is the earlier receiver draft with a Microchip SAMR34.

## License

Hardware: [CERN-OHL-P v2](hardware/LICENSE). Firmware: [MIT License](firmware/LICENSE).

73 de DJ0SH
