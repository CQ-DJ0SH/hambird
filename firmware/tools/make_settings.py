#!/usr/bin/env python3
"""Creates settings.bin with the personal data of one receiver: call sign, contact text and the
update key of the network. Flash it once over SWD to 0x0803F000; firmware updates leave it alone.

  make_settings.py --new-key                       creates network.key (once per network)
  make_settings.py DL1XYZ "Max Mustermann" "Tel. 030 1234567" "max@example.org"

The update key authenticates firmware sent over the air. Every receiver of a network carries the
same key, and so does the transmitter. Never publish network.key."""
import argparse, pathlib, secrets, struct, sys, zlib

HERE = pathlib.Path(__file__).resolve().parent.parent
ADDRESS = 0x0803F000
ALPHABET = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/")


def build(callsign: str, contact, net_id: int, key: bytes) -> bytes:
    callsign = callsign.upper()
    if not 1 <= len(callsign) <= 9 or set(callsign) - ALPHABET:
        raise ValueError("call sign: 1 to 9 characters from A-Z, 0-9 and /")
    if len(contact) > 5:
        raise ValueError("at most 5 contact lines")
    if len(key) != 32:
        raise ValueError("the update key must have 32 bytes")
    lines = b""
    for text in list(contact) + [""] * (5 - len(contact)):
        raw = text.encode("utf-8")
        if len(raw) > 23:
            raise ValueError(f"contact line too long (23 bytes at most): {text!r}")
        lines += raw.ljust(24, b"\0")
    body = struct.pack("<4s10sBB", b"HBS1", callsign.encode().ljust(10, b"\0"), net_id, 0) + lines + key
    return body + struct.pack("<I", zlib.crc32(body))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("callsign", nargs="?")
    p.add_argument("contact", nargs="*", help="up to 5 lines for the Contact screen")
    p.add_argument("--net-id", type=lambda x: int(x, 0), default=0, help="LoRa sync word, 0 = default of the firmware")
    p.add_argument("--key-file", type=pathlib.Path, default=HERE / "network.key")
    p.add_argument("--no-key", action="store_true", help="receiver without updates over the air")
    p.add_argument("--new-key", action="store_true", help="create the key file and exit")
    p.add_argument("--output", type=pathlib.Path, default=HERE / "settings.bin")
    a = p.parse_args()

    if a.new_key:
        if a.key_file.exists():
            sys.exit(f"{a.key_file} already exists. Back it up and remove it to create a new one.")
        with open(a.key_file, "x") as f:
            f.write(secrets.token_hex(32) + "\n")
        a.key_file.chmod(0o600)
        print(f"Written: {a.key_file}")
        return
    if not a.callsign:
        p.error("call sign missing")
    if a.no_key:
        key = bytes(32)
    elif a.key_file.exists():
        key = bytes.fromhex(a.key_file.read_text().strip())
    else:
        sys.exit(f"{a.key_file} not found. Create it with --new-key or pass --no-key.")
    try:
        data = build(a.callsign, a.contact, a.net_id, key)
    except ValueError as e:
        sys.exit(str(e))
    a.output.write_bytes(data)
    print(f"Written: {a.output} ({len(data)} bytes)")
    print(f"Flash:   STM32_Programmer_CLI -c port=SWD -w {a.output} 0x{ADDRESS:08X}")


if __name__ == "__main__":
    main()
