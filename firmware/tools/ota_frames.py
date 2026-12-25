#!/usr/bin/env python3
"""Transmitter side of the firmware update over the air.

  ota_frames.py info   firmware.bin --version 2     size, number of fragments, time on air
  ota_frames.py frames firmware.bin --version 2     one frame per line in hex, START first

A HamBird receiver cannot answer. The transmitter therefore sets bit 2 of the beacon's announce
byte and sends the frames of this list behind the beacon, a few per minute, START first and again
at the beginning of every round. It repeats the whole list until enough rounds have passed; a
receiver keeps what it has and only waits for the fragments it missed.

Each line lacks only the second header byte (sender ID and time slot), which the transmitter
fills in when it sends the frame: the placeholder is "ss". The update key is read from
network.key (see make_settings.py)."""
import argparse, hashlib, hmac, math, pathlib, struct, sys, zlib

PROTOCOL_VERSION = 0
OTA_START, OTA_DATA = 4, 5
HERE = pathlib.Path(__file__).resolve().parent.parent


class Update:
    def __init__(self, image: bytes, version: int, variant: int, key: bytes, fragment: int = 96):
        if fragment % 8 or not 8 <= fragment <= 96:
            raise ValueError("fragment size must be a multiple of 8 from 8 to 96")
        if len(key) != 32 or not any(key):
            raise ValueError("the update key must have 32 bytes and must not be all zero")
        if not image:
            raise ValueError("the image is empty")
        self.image, self.version, self.fragment = image, version, fragment
        self.crc = zlib.crc32(image)
        head = struct.pack(">IIHBB", len(image), self.crc, version, variant, fragment)
        self.start = head + hmac.new(key, head + image, hashlib.sha256).digest()[:16]
        self.count = (len(image) + fragment - 1) // fragment
        if self.count > 2048:
            raise ValueError("too many fragments")

    def data(self, index: int) -> bytes:
        part = self.image[index * self.fragment:(index + 1) * self.fragment]
        return struct.pack(">HH", self.crc & 0xFFFF, index) + part

    def bodies(self):
        """(message type, body) of every frame of one round"""
        yield OTA_START, self.start
        for i in range(self.count):
            yield OTA_DATA, self.data(i)


def airtime(payload: int, sf: int = 9, bw: int = 125000, cr: int = 5, preamble: int = 8) -> float:
    blocks = max(math.ceil((8 * payload - 4 * sf + 44) / (4 * sf)), 0)
    return (preamble + 4.25 + 8 + blocks * cr) * 2 ** sf / bw


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["info", "frames"])
    p.add_argument("image", type=pathlib.Path, help=".pio/build/pager/firmware.bin")
    p.add_argument("--version", type=int, required=True, help="FW_VERSION of the image")
    p.add_argument("--variant", type=int, default=0, help="HW_VARIANT of the image")
    p.add_argument("--fragment", type=int, default=96, help="bytes per frame")
    p.add_argument("--key-file", type=pathlib.Path, default=HERE / "network.key")
    a = p.parse_args()
    if not a.key_file.exists():
        sys.exit(f"{a.key_file} not found. Create it with make_settings.py --new-key.")
    try:
        up = Update(a.image.read_bytes(), a.version, a.variant, bytes.fromhex(a.key_file.read_text().strip()), a.fragment)
    except ValueError as e:
        sys.exit(str(e))

    if a.mode == "info":
        total = airtime(2 + len(up.start)) + sum(airtime(2 + len(up.data(i))) for i in range(up.count))
        print(f"Image: {len(up.image)} bytes, version {up.version}, {up.count} fragments of {up.fragment} bytes")
        print(f"Time on air for one round: {total:.0f} s ({total / 60:.1f} min) at SF9/125 kHz")
    else:
        for kind, body in up.bodies():
            print(f"{kind << 4 | PROTOCOL_VERSION:02x}ss{body.hex()}")


if __name__ == "__main__":
    main()
