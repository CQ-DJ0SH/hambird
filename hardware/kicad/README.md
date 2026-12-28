# KiCad schematics

| Project | Preview | Open in KiCad |
|---|---|---|
| Receiver (STM32WLE5CC) | [hambird-receiver.pdf](hambird-receiver/hambird-receiver.pdf) | `hambird-receiver/hambird-receiver.kicad_pro` |
| Transmitter (Raspberry Pi, SX1268, RA60H3847M1) | [hambird-transmitter.pdf](hambird-transmitter/hambird-transmitter.pdf) | `hambird-transmitter/hambird-transmitter.kicad_pro` |
| Transmitter unit (Pico 2 W, SX1268, RA60H4047M1, 50 W), draft 0.9 | [hambird-transmitter-pico.pdf](hambird-transmitter-pico/hambird-transmitter-pico.pdf) | `hambird-transmitter-pico/hambird-transmitter-pico.kicad_pro` |

Status: schematics only, **no board layout**, nothing built. Written with KiCad 10; the files use the KiCad 9 format.

The schematics are generated: `gen_receiver.py` and `gen_transmitter.py` hold the netlist and the placement,
`schgen.py` writes the KiCad files (the generator comes from the cybersnip project). Parts are connected by net
labels on short stubs instead of drawn wires, so the result can be checked by machine:

    python3 gen_receiver.py    && python3 check.py hambird-receiver
    python3 gen_transmitter.py && python3 check.py hambird-transmitter
    python3 gen_transmitter_pico.py && python3 check.py hambird-transmitter-pico

Bills of materials: `python3 make_bom.py` exports the parts of the three schematics and adds the part to order;
the results are [hambird-receiver-bom.csv](hambird-receiver/hambird-receiver-bom.csv) and
[hambird-transmitter-bom.csv](hambird-transmitter/hambird-transmitter-bom.csv). "Open" means that only the
requirement is fixed and the type is still to be chosen.

`check.py` runs the KiCad ERC and compares the exported netlist with the nets the generator intended
(`expected_nets.json`). Both schematics pass with 0 ERC violations. That only shows the files are consistent,
not that the circuit works. Changes made in the KiCad editor are lost when the generator runs again.

Differences from the drawn schematics in the parent folder:

- Transmitter: the cavity band-pass and the antenna are external and appear only as a note; the USB link between
  the audio adapter and the Raspberry Pi is not drawn.
- Modules (SX1268 module, DC/DC converter, USB audio adapter) have no pin numbers: they depend on the part chosen.
- Footprints are assigned only where the package is certain.

## Transmitter unit with the Pico 2 W

A block diagram of the unit is drawn by `hardware/blockdiagram_transmitter_pico.py`
([German](../hambird-sendeeinheit-blockschaltbild.svg), [English](../hambird-transmitter-unit-block-diagram.svg)).

The drawing of it shown on hambird.de comes from `../schematic_transmitter_pico.py`
([German](../hambird-sendeeinheit-schaltplan.svg), [English](../hambird-transmitter-unit-schematic.svg)).

A second way to build the transmitter: a unit of its own that the HamBird server controls over Wi-Fi
([how they talk](../../docs/transmitter-api.md)). A Raspberry Pi Pico 2 W drives the SX1268 module, sets
the PA's gate voltage through a D/A converter (TX enable and power in one), measures forward and reflected power
behind the low-pass, and shows its state on four LEDs. No bill of materials yet.

- **Packages:** no DIP. D/A converter, operational amplifier and both detectors are SOIC-8, the isolated DC/DC
  converter is surface-mount; the Pico sits on socket strips, resistors, capacitors and LEDs are wired. The SX1268
  module has castellated pads at 1.27 mm (soldered by hand to an adapter), and the four capacitors of the low-pass are
  porcelain chips, because wire leads are inductors at 434 MHz and the capacitors carry the full RF current.
- **Supply:** the isolated converter feeds the logic only. PA and logic share the RF ground in any case, so the
  two grounds meet at one point (NT1). The unit as a whole is isolated from the station when its supply (12.5 to 13.8 V) comes from
  a supply of its own, since Wi-Fi is its only other connection besides the antenna.
- **Wi-Fi in a metal case:** the Pico 2 W has its antenna on the board and no socket for another one. Either it sits
  directly behind a window of plastic in the case wall, on the side away from the PA, in a chamber of its own with
  feed-through capacitors on its lines; or a board with an antenna socket (U.FL to an SMA socket in the wall) takes
  its place, which changes the firmware's target but not the circuit.
- **First settings:** a unit without settings opens a hotspot with a page for them; SW2 at GP6, held at the
  start, opens it again later ([firmware](../../transmitter/README.md)).
- **Firmware over Wi-Fi:** the boot ROM of the Pico 2 W holds two firmware slots. A new firmware goes into the
  free one, runs on trial, and the one before comes back by itself if the new one does not confirm itself.
