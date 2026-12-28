"""The link to the HamBird server (docs/transmitter-api.md): a small WebSocket client over asyncio streams and
the sealed envelope every message travels in. Runs under MicroPython and under Python. ws:// only: the link is
meant for the local network, and the envelope keeps others from giving orders, it does not hide anything."""
import asyncio
import binascii
import hashlib
import json
import os


def hmac_sha256(key, data):
    if len(key) > 64:
        key = hashlib.sha256(key).digest()
    key = key + bytes(64 - len(key))
    inner = hashlib.sha256(bytes([b ^ 0x36 for b in key]) + data).digest()
    return hashlib.sha256(bytes([b ^ 0x5C for b in key]) + inner).digest()


def mac(key, direction, nonce, n, body):
    return binascii.hexlify(hmac_sha256(key, ("%s:%s:%d:%s" % (direction, nonce, n, body)).encode())).decode()


def same(a, b):
    """Compares two texts without stopping at the first difference."""
    if len(a) != len(b):
        return False
    diff = 0
    for x, y in zip(a.encode(), b.encode()):
        diff |= x ^ y
    return diff == 0


class Seal:
    """One connection: seals what the unit sends and opens what the server sent."""

    def __init__(self, key, nonce):
        self.key, self.nonce, self.sent, self.seen = key, nonce, 0, 0

    def write(self, msg):
        self.sent += 1
        body = json.dumps(msg)
        return json.dumps({"n": self.sent, "body": body, "mac": mac(self.key, "u", self.nonce, self.sent, body)})

    def read(self, text):
        try:
            env = json.loads(text)
            n, body, sign = env["n"], env["body"], env["mac"]
            if not isinstance(n, int) or not isinstance(body, str) or not isinstance(sign, str):
                raise ValueError
        except (ValueError, TypeError, KeyError):
            raise ValueError("no envelope")
        if n <= self.seen:
            raise ValueError("old counter")
        if not same(mac(self.key, "s", self.nonce, n, body), sign):
            raise ValueError("wrong mac")
        self.seen = n
        msg = json.loads(body)
        if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
            raise ValueError("no message")
        return msg


def split_url(url):
    """ws://host[:port]/path as (host, port, path)."""
    if not url.startswith("ws://"):
        raise ValueError("the server address must start with ws://")
    rest = url[5:]
    i = rest.find("/")
    host, path = (rest, "/") if i < 0 else (rest[:i], rest[i:])
    if ":" in host:
        host, port = host.rsplit(":", 1)
        return host, int(port), path
    return host, 80, path


class WebSocket:
    MAX = 8192

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    @classmethod
    async def connect(cls, url):
        host, port, path = split_url(url)
        reader, writer = await asyncio.open_connection(host, port)
        key = binascii.b2a_base64(os.urandom(16)).strip().decode()
        writer.write(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (path, host, port, key)).encode())
        await writer.drain()
        line = await reader.readline()
        if b" 101 " not in line:
            writer.close()
            raise OSError("the server refused the connection: " + line.decode().strip()[:60])
        while True:
            line = await reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
        return cls(reader, writer)

    async def _frame(self, opcode, data):
        n, mask = len(data), os.urandom(4)
        head = bytes((0x80 | opcode, 0x80 | n)) if n < 126 else bytes((0x80 | opcode, 0x80 | 126, n >> 8, n & 0xFF))
        self.writer.write(head + mask + bytes([b ^ mask[i & 3] for i, b in enumerate(data)]))
        await self.writer.drain()

    async def send(self, text):
        await self._frame(1, text.encode())

    async def recv(self):
        """The next text message. OSError when the server closed or sent something this client does not take."""
        while True:
            head = await self.reader.readexactly(2)
            opcode, n = head[0] & 0x0F, head[1] & 0x7F
            if n == 126:
                ext = await self.reader.readexactly(2)
                n = (ext[0] << 8) | ext[1]
            if n == 127 or n > self.MAX or head[1] & 0x80 or not head[0] & 0x80:
                raise OSError("frame not accepted")
            data = await self.reader.readexactly(n) if n else b""
            if opcode == 1:
                return data.decode()
            if opcode == 9:
                await self._frame(10, data)
            elif opcode == 8:
                raise OSError("closed by the server")

    async def close(self):
        try:
            self.writer.close()
            await self.writer.wait_closed()
        except Exception:
            pass
