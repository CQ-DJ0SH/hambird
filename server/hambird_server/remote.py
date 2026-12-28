"""The link to a transmitter unit of its own (docs/transmitter-api.md): what goes over the WebSocket
/ws/transmitter, without any I/O, so it can be tested. The unit keeps the minute and sends the frames itself;
the server hands it settings, calls and the list of stations heard, and takes its reports.

Every message after the server's challenge travels in an envelope {"n", "body", "mac"}: `body` is the message
as JSON text, `n` a counter that only grows, `mac` = HMAC-SHA256(key, "<direction>:<nonce>:<n>:<body>") with
direction "s" (server to unit) or "u" (unit to server). The nonce is the one of this connection.

The unit gives times as whole milliseconds since 1970 (MicroPython's floats are too short for seconds with a
fraction); here they become seconds.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import re

KEY_RE = re.compile(r"^[0-9a-f]{64}$")
BODY_MAX = 4096
# What of the settings the unit is told, and under which name
CONFIG = ("enabled", "frequency", "sf", "bw", "cr", "preamble", "net_id", "sender", "slot", "beacon", "call_repeats",
          "broadcast_min", "duty_limit", "pa_level", "swr_limit", "temp_limit", "lost_contact_s")
STATES = ("off", "starting", "ready", "fault", "updating")
FIRMWARE_RE = re.compile(r"^hambird/[a-z0-9_]+\.py$")       # what of the firmware goes to a unit over the link
FIRMWARE_SKIP = ("hambird/sim.py",)
IMAGE_RE = re.compile(r"^[a-z0-9_-]{1,40}\.bin$")            # a unit with the firmware in C names the one file it takes
IMAGE_MAX = 1 << 20
VERSION_MARK = re.compile(rb"HBUNIT-VERSION=([0-9A-Za-z.+-]{1,24})\x00")
_images: dict = {}                                            # (path, mtime, size) -> what firmware() found
CHUNK = 1024
OTA_STATES = ("fetching", "checked", "restarting", "done", "failed")
KINDS = ("beacon", "call", "broadcast")


def mac(key: bytes, direction: str, nonce: str, n: int, body: str) -> str:
    return hmac.new(key, f"{direction}:{nonce}:{n}:{body}".encode(), hashlib.sha256).hexdigest()


class Link:
    """One connection: seals what the server sends and opens what the unit sent."""

    def __init__(self, key: bytes, nonce: str) -> None:
        self.key, self.nonce, self.sent, self.seen = key, nonce, 0, 0

    def write(self, msg: dict) -> str:
        self.sent += 1
        body = json.dumps(msg, separators=(",", ":"))
        return json.dumps({"n": self.sent, "body": body, "mac": mac(self.key, "s", self.nonce, self.sent, body)})

    def read(self, text: str) -> dict:
        """The message inside an envelope from the unit. ValueError if the envelope is not sound, its counter
        is not ahead of the last one, or its mac is wrong."""
        try:
            env = json.loads(text)
            n, body, sign = env["n"], env["body"], env["mac"]
        except (ValueError, TypeError, KeyError):
            raise ValueError("no envelope") from None
        if isinstance(n, bool) or not isinstance(n, int) or not isinstance(body, str) or not isinstance(sign, str) or len(body) > BODY_MAX:
            raise ValueError("no envelope")
        if n <= self.seen:
            raise ValueError("old counter")
        if not hmac.compare_digest(mac(self.key, "u", self.nonce, n, body), sign.lower()):
            raise ValueError("wrong mac")
        self.seen = n
        try:
            msg = json.loads(body)
        except ValueError:
            raise ValueError("body is not JSON") from None
        if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
            raise ValueError("no message")
        return msg


def config_message(settings: dict) -> dict:
    """The settings as the unit gets them: `drive_dbm` is the power at its radio chip, on only while sending is on."""
    return {"t": "config", **{k: settings[k] for k in CONFIG}, "enabled": settings["enabled"] and settings["transmit"],
            "drive_dbm": settings["power"]}


def number(v, low: float, high: float):
    """v if it is a number inside the range, else None: a unit's report is shown, never trusted."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not low <= v <= high:
        return None
    return v


def text(v, n: int = 40) -> str:
    return "".join(c for c in v[:n] if c.isprintable()) if isinstance(v, str) else ""


def hello(msg: dict) -> dict:
    image = text(msg.get("image"), 44)
    return {"id": text(msg.get("id"), 24), "board": text(msg.get("board")), "firmware": text(msg.get("firmware"), 24),
            "reset": text(msg.get("reset")), "image": image if IMAGE_RE.match(image) else ""}


def status(msg: dict) -> dict:
    """A status report with every value checked; what is missing or out of range is None."""
    counts = msg.get("counts") if isinstance(msg.get("counts"), dict) else {}
    queue = msg.get("queue") if isinstance(msg.get("queue"), list) else []
    return {"state": msg.get("state") if msg.get("state") in STATES else "fault", "fault": text(msg.get("fault")),
            "clock_synced": msg.get("clock_synced") if isinstance(msg.get("clock_synced"), bool) else None,
            "next": (number(msg.get("next"), 0, 1e14) or 0) / 1000, "last_beacon": (number(msg.get("last_beacon"), 0, 1e14) or 0) / 1000,
            "late_ms": number(msg.get("late_ms"), -60000, 60000),
            "fwd_w": number(msg.get("fwd_w"), 0, 1000), "rev_w": number(msg.get("rev_w"), 0, 1000), "swr": number(msg.get("swr"), 1, 99),
            "temp_c": number(msg.get("temp_c"), -40, 150), "pa_level": number(msg.get("pa_level"), 0, 4095),
            "wifi_dbm": number(msg.get("wifi_dbm"), -120, 0), "uptime": number(msg.get("uptime"), 0, 1e10),
            "counts": {k: int(number(counts.get(k), 0, 1e9) or 0) for k in KINDS},
            "queue": [{"target": text(q.get("target"), 9), "source": text(q.get("source"), 9), "left": int(number(q.get("left"), 0, 99) or 0)}
                      for q in queue[:20] if isinstance(q, dict)]}


def frame(msg: dict) -> tuple[float, str, bytes, dict] | None:
    """A frame the unit reports as sent: (time, kind, the bytes, what the bridge measured). None if it is not sound."""
    ts, kind, raw = number(msg.get("ts"), 0, 1e14), msg.get("kind"), msg.get("hex")
    if ts is None or kind not in KINDS or not isinstance(raw, str) or len(raw) > 512:
        return None
    try:
        data = bytes.fromhex(raw)
    except ValueError:
        return None
    return ts / 1000, kind, data, {"fwd_w": number(msg.get("fwd_w"), 0, 1000), "swr": number(msg.get("swr"), 1, 99)}


def firmware(folder, image: str = "") -> dict | None:
    """The firmware in `folder` as a unit is told of it: its version and every file with size and SHA-256.
    None if there is none.

    A unit with the MicroPython firmware gets the files of the folder hambird (version: VERSION in
    hambird/unit.py); main.py with the way back to the old firmware, and config.py with the Wi-Fi password and
    the key, stay as they are on the unit. A unit with the firmware in C names its `image`, one file in the
    folder bin, whose version is written inside it."""
    if image:
        if not IMAGE_RE.match(image):
            return None
        try:
            p = folder / "bin" / image
            st = p.stat()
            key = (str(p), st.st_mtime_ns, st.st_size)
            if key not in _images:
                data = p.read_bytes()
                version = VERSION_MARK.search(data)
                _images.clear()
                _images[key] = {"version": version.group(1).decode(), "files": [
                    {"path": "bin/" + image, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}]} \
                    if version and 0 < len(data) <= IMAGE_MAX else None
            return _images[key]
        except OSError:
            return None
    try:
        files = sorted(p for p in (folder / "hambird").iterdir() if p.is_file())
        version = re.search(r'^VERSION = "([0-9A-Za-z.+-]{1,24})"', (folder / "hambird" / "unit.py").read_text(), re.M)
    except OSError:
        return None
    out = []
    for p in files:
        path = "hambird/" + p.name
        if FIRMWARE_RE.match(path) and path not in FIRMWARE_SKIP:
            data = p.read_bytes()
            if data:
                out.append({"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    return {"version": version.group(1), "files": out} if version and out else None


def firmware_chunk(folder, msg: dict) -> dict | None:
    """The piece of a firmware file a unit asks for with ota_get; None if it asks for anything else."""
    path, offset = msg.get("path"), msg.get("offset")
    if not isinstance(path, str) or path in FIRMWARE_SKIP:
        return None
    if not FIRMWARE_RE.match(path) and not (path.startswith("bin/") and IMAGE_RE.match(path[4:])):
        return None
    if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset < 1 << 20:
        return None
    try:
        with open(folder / path, "rb") as f:
            f.seek(offset)
            data = f.read(CHUNK)
    except OSError:
        return None
    return {"t": "ota_data", "path": path, "offset": offset, "data": base64.b64encode(data).decode()}


def ota(msg: dict) -> dict:
    return {"state": msg.get("state") if msg.get("state") in OTA_STATES else "failed", "detail": text(msg.get("detail"), 60)}
