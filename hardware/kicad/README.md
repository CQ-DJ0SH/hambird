# KiCad schematics

| Project | Preview | Open in KiCad |
|---|---|---|
| Receiver (STM32WLE5CC) | [hambird-receiver.pdf](hambird-receiver/hambird-receiver.pdf) | `hambird-receiver/hambird-receiver.kicad_pro` |
| Transmitter (Raspberry Pi, SX1268, RA60H3847M1) | [hambird-transmitter.pdf](hambird-transmitter/hambird-transmitter.pdf) | `hambird-transmitter/hambird-transmitter.kicad_pro` |

Status: schematics only, **no board layout**, nothing built. Written with KiCad 10; the files use the KiCad 9 format.

The schematics are generated: `gen_receiver.py` and `gen_transmitter.py` hold the netlist and the placement,
`schgen.py` writes the KiCad files (the generator comes from the cybersnip project). Parts are connected by net
labels on short stubs instead of drawn wires, so the result can be checked by machine:

    python3 gen_receiver.py    && python3 check.py hambird-receiver
    python3 gen_transmitter.py && python3 check.py hambird-transmitter

Bills of materials: `python3 make_bom.py` exports the parts of both schematics and adds the part to order;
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
