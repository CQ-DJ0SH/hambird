"""HamBird air protocol, the parts the server needs. Mirrors firmware/lib/protocol."""
from __future__ import annotations

VERSION = 0
CALL_BYTES = 6
CALL_CHARS = 9
LIST_MAX = 16
BEACON, CALL, BROADCAST = 1, 2, 3


def _digit(c: str) -> int:
    c = c.upper()
    if "A" <= c <= "Z":
        return ord(c) - ord("A") + 1
    if "0" <= c <= "9":
        return ord(c) - ord("0") + 27
    if c == "/":
        return 37
    raise ValueError(f"character {c!r} not allowed in a call sign")


def pack_call(text: str) -> bytes:
    """Call sign (A-Z, 0-9, '/', at most 9 characters) as a base-38 number in 6 bytes."""
    if not 0 < len(text) <= CALL_CHARS:
        raise ValueError("call sign must have 1 to 9 characters")
    v = 0
    for i in range(CALL_CHARS):
        v = v * 38 + (_digit(text[i]) if i < len(text) else 0)
    return v.to_bytes(CALL_BYTES, "big")


def is_call(text: str) -> bool:
    try:
        pack_call(text)
        return True
    except ValueError:
        return False


def _head(kind: int, sender: int, slot: int) -> bytes:
    return bytes(((kind << 4) | VERSION, ((sender & 0x0F) << 4) | (slot & 0x0F)))


def build_call(sender: int, slot: int, target: str, source: str) -> bytes:
    return _head(CALL, sender, slot) + pack_call(target) + pack_call(source)


def build_broadcast(sender: int, slot: int, calls: list[str]) -> bytes:
    calls = calls[:LIST_MAX]
    return _head(BROADCAST, sender, slot) + bytes((len(calls),)) + b"".join(pack_call(c) for c in calls)


SLOT_S = 3.75                     # the minute has 16 slots of this length
ANNOUNCE_CALL, ANNOUNCE_BROADCAST, ANNOUNCE_OTA = 1, 2, 4
KINDS = {BEACON: "beacon", CALL: "call", BROADCAST: "broadcast", 4: "ota_start", 5: "ota_data"}


def build_beacon(sender: int, slot: int, minute: int, announce: int) -> bytes:
    """The time signal of a minute: minutes since 1970-01-01 UTC and what follows in this slot."""
    return _head(BEACON, sender, slot) + (minute & 0xFFFFFFFF).to_bytes(4, "big") + bytes((announce & 0xFF,))


def unpack_call(data: bytes) -> str:
    v, out = int.from_bytes(data[:CALL_BYTES], "big"), []
    for _ in range(CALL_CHARS):
        v, d = divmod(v, 38)
        out.append("" if d == 0 else chr(d - 1 + 65) if d <= 26 else chr(d - 27 + 48) if d <= 36 else "/")
    return "".join(reversed(out))


def airtime(n: int, sf: int = 9, bw: int = 125000, cr: int = 5, preamble: int = 8) -> float:
    """Seconds on air of a frame with n payload bytes (explicit header, CRC on), as firmware/lib/protocol
    computes it; above 16 ms per symbol the chip sends with low data rate optimisation, two bits less a symbol."""
    ldro = (1 << sf) / bw > 0.016
    per = 4 * (sf - 2 if ldro else sf)
    bits = 8 * n - 4 * sf + 28 + 16
    blocks = -(-bits // per) if bits > 0 else 0
    quarters = 4 * preamble + 17 + 32 + 4 * blocks * cr
    return quarters * (1 << sf) / (4 * bw)


def describe(data: bytes) -> dict:
    """What a received frame says, for the dashboard. Anything that is not a frame of this protocol
    comes back with kind "unknown"."""
    if len(data) < 2 or (data[0] & 0x0F) != VERSION or (data[0] >> 4) not in KINDS:
        return {"kind": "unknown", "text": ""}
    kind, out = data[0] >> 4, {"sender": data[1] >> 4, "slot": data[1] & 0x0F}
    body = data[2:]
    if kind == BEACON and len(body) == 5:
        minute, announce = int.from_bytes(body[:4], "big"), body[4]
        what = [n for bit, n in ((1, "Ruf"), (2, "Broadcast"), (4, "Firmware")) if announce & bit]
        text = f"Minute {minute}" + (", folgt: " + ", ".join(what) if what else "")
    elif kind == CALL and len(body) == 2 * CALL_BYTES:
        text = f"{unpack_call(body[:6])} von {unpack_call(body[6:])}"
    elif kind == BROADCAST and body and len(body) == 1 + body[0] * CALL_BYTES and body[0] <= LIST_MAX:
        text = " ".join(unpack_call(body[1 + i * 6:7 + i * 6]) for i in range(body[0]))
    elif kind in (4, 5):
        text = f"{len(body)} Bytes"
    else:
        return {"kind": "unknown", "text": ""}
    return {"kind": KINDS[kind], "text": text, **out}
