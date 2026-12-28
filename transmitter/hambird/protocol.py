"""HamBird air protocol, the parts a transmitter needs. Mirrors server/hambird_server/protocol.py.
Runs under MicroPython and under Python."""

VERSION = 0
CALL_BYTES = 6
CALL_CHARS = 9
LIST_MAX = 16
BEACON, CALL, BROADCAST = 1, 2, 3
SLOT_MS = 3750                    # the minute has 16 slots of this length
ANNOUNCE_CALL, ANNOUNCE_BROADCAST = 1, 2


def _digit(c):
    c = c.upper()
    if "A" <= c <= "Z":
        return ord(c) - 64
    if "0" <= c <= "9":
        return ord(c) - 48 + 27
    if c == "/":
        return 37
    raise ValueError("character not allowed in a call sign")


def pack_call(text):
    """Call sign (A-Z, 0-9, '/', at most 9 characters) as a base-38 number in 6 bytes."""
    if not 0 < len(text) <= CALL_CHARS:
        raise ValueError("call sign must have 1 to 9 characters")
    v = 0
    for i in range(CALL_CHARS):
        v = v * 38 + (_digit(text[i]) if i < len(text) else 0)
    return v.to_bytes(CALL_BYTES, "big")


def is_call(text):
    try:
        pack_call(text)
        return True
    except (ValueError, TypeError):
        return False


def _head(kind, sender, slot):
    return bytes(((kind << 4) | VERSION, ((sender & 0x0F) << 4) | (slot & 0x0F)))


def build_beacon(sender, slot, minute, announce):
    """The time signal of a minute: minutes since 1970-01-01 UTC and what follows in this slot."""
    return _head(BEACON, sender, slot) + (minute & 0xFFFFFFFF).to_bytes(4, "big") + bytes((announce & 0xFF,))


def build_call(sender, slot, target, source):
    return _head(CALL, sender, slot) + pack_call(target) + pack_call(source)


def build_broadcast(sender, slot, calls):
    calls = calls[:LIST_MAX]
    return _head(BROADCAST, sender, slot) + bytes((len(calls),)) + b"".join([pack_call(c) for c in calls])


def airtime_ms(n, sf=9, bw=125000, cr=5, preamble=8):
    """Milliseconds on air of a frame with n payload bytes (explicit header, CRC on); above 16 ms per symbol
    the chip sends with low data rate optimisation, two bits less a symbol."""
    ldro = (1 << sf) * 1000 > 16 * bw
    per = 4 * (sf - 2 if ldro else sf)
    bits = 8 * n - 4 * sf + 28 + 16
    blocks = -(-bits // per) if bits > 0 else 0
    quarters = 4 * preamble + 17 + 32 + 4 * blocks * cr
    return quarters * (1 << sf) * 1000 // (4 * bw) + 1
