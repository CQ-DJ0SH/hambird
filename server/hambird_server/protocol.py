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
