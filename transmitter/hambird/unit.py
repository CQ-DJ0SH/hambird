"""The transmitter unit: keeps the minute, sends beacon, calls and broadcast in its time slot, watches SWR,
temperature and airtime, and talks to the HamBird server (docs/transmitter-api.md). Everything that touches
hardware goes through `board` (board.py on the Pico, sim.py on a desk). Runs under MicroPython and Python.

Times are whole milliseconds since 1970: MicroPython's floats are too short for them."""
import asyncio
import binascii
import hashlib
import json
import os
import time

from . import protocol
from .link import Seal, WebSocket

VERSION = "0.2.1"
DEFAULTS = {"enabled": False, "frequency": 434900000, "sf": 9, "bw": 125000, "cr": 5, "preamble": 8, "net_id": 0x2B,
            "sender": 1, "slot": 0, "beacon": True, "call_repeats": 3, "broadcast_min": 10, "duty_limit": 10,
            "drive_dbm": 17, "pa_level": 0, "swr_limit": 2.5, "temp_limit": 70, "lost_contact_s": 300}
RANGES = {"frequency": (150000000, 960000000), "sf": (5, 12), "cr": (5, 8), "preamble": (6, 64), "net_id": (0, 255),
          "sender": (0, 15), "slot": (0, 15), "call_repeats": (1, 10), "broadcast_min": (0, 1440), "duty_limit": (0.1, 100),
          "drive_dbm": (-9, 22), "pa_level": (0, 4095), "swr_limit": (1.2, 10), "temp_limit": (30, 100), "lost_contact_s": (60, 3600)}
BANDWIDTHS = (7800, 10400, 15600, 20800, 31250, 41700, 62500, 125000, 250000, 500000)
GAP_MS = 30                       # pause between two frames of a slot
LEAD_MS = 400                     # this long before the slot the frames are built
SETTLE_MS = 10                    # the gate voltage settles before the frame
HOUR_MS = 3600000
STATUS_MS = 10000
SILENT_MS = 45000                 # nothing from the server for this long: connect anew
SWR_MIN_W = 0.5                   # below this forward power the bridge says nothing about the antenna
SETTINGS_FILE = "settings.json"
OTA_FILE = "ota.json"             # written before new files are put in place, removed when they have proved themselves
OTA_FILES_MAX, OTA_SIZE_MAX = 16, 65536
OTA_WAIT_S = 20                   # for one piece of a file
TRIAL_MS = 180000                 # a firmware on trial that the server has not answered by then starts anew


def ota_path_ok(path):
    """Only files of the folder hambird are replaced: not main.py, which holds the way back, and not config.py."""
    if not isinstance(path, str) or not path.startswith("hambird/") or not path.endswith(".py") or len(path) > 40:
        return False
    name = path[8:-3]
    return len(name) > 0 and all("a" <= c <= "z" or "0" <= c <= "9" or c == "_" for c in name)


def exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def file_sha(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                data = f.read(1024)
                if not data:
                    break
                h.update(data)
        return hexlify(h.digest())
    except OSError:
        return ""


def check(values, base=None):
    """Settings as they are used: what is missing comes from `base`, every value inside its range.
    ValueError with the name of the first value that is not."""
    out = dict(base or DEFAULTS)
    for k in out:
        if k in values:
            out[k] = values[k]
    for k in ("enabled", "beacon"):
        if not isinstance(out[k], bool):
            raise ValueError(k)
    for k, (low, high) in RANGES.items():
        v = out[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
            raise ValueError(k)
        if k not in ("duty_limit", "swr_limit"):
            out[k] = int(v)
    if out["bw"] not in BANDWIDTHS:
        raise ValueError("bw")
    return out


def airtime_ms(s, n):
    return protocol.airtime_ms(n, s["sf"], s["bw"], s["cr"], s["preamble"])


def plan(s, minute, queue, heard, budget_ms):
    """The frames of one minute, in the order sent: the beacon, the calls that wait, the broadcast when it is
    due. `queue` is counted down here; `budget_ms` is the airtime the limit still allows. Everything has to fit
    into the slot; what does not waits for the next minute. Without the beacon nothing is sent."""
    if not s["beacon"]:
        return []
    room = min(protocol.SLOT_MS - 250, budget_ms) - airtime_ms(s, 7)
    if room < 0:
        return []
    frames, announce = [], 0
    for item in queue:
        frame = protocol.build_call(s["sender"], s["slot"], item["target"], item["source"])
        cost = airtime_ms(s, len(frame)) + GAP_MS + SETTLE_MS
        if item["left"] > 0 and cost <= room:
            room -= cost
            item["left"] -= 1
            frames.append(("call", frame))
            announce |= protocol.ANNOUNCE_CALL
    queue[:] = [item for item in queue if item["left"] > 0]
    if s["broadcast_min"] and heard and minute % s["broadcast_min"] == 0:
        frame = protocol.build_broadcast(s["sender"], s["slot"], heard)
        if airtime_ms(s, len(frame)) + GAP_MS + SETTLE_MS <= room:
            frames.append(("broadcast", frame))
            announce |= protocol.ANNOUNCE_BROADCAST
    return [("beacon", protocol.build_beacon(s["sender"], s["slot"], minute, announce))] + frames


def swr_of(fwd_w, rev_w):
    """The standing wave ratio from forward and reflected power; None below SWR_MIN_W forward."""
    if fwd_w is None or rev_w is None or fwd_w < SWR_MIN_W:
        return None
    if rev_w >= fwd_w:
        return 99.0
    r = (rev_w / fwd_w) ** 0.5
    return min(99.0, (1 + r) / (1 - r))


def hexlify(data):
    return "".join(["%02x" % b for b in data])


class Unit:
    def __init__(self, board, url, key, unit_id, ntp="pool.ntp.org", data_dir="", boot_note=""):
        self.board, self.url, self.key, self.id, self.ntp = board, url, key, unit_id, ntp
        self.root, self.boot_note = data_dir, boot_note
        self.file = data_dir + SETTINGS_FILE
        self.ota = self.chunk = None          # the firmware being fetched, and the piece that came last
        self.trial = exists(data_dir + OTA_FILE)
        self.s = dict(DEFAULTS)
        self.stopped = False                  # the server said stop: off until its next config
        self.queue, self.heard, self.out = [], [], []
        self.sent = []                        # (time, airtime) of the last hour, both in ms
        self.counts = {"beacon": 0, "call": 0, "broadcast": 0}
        self.fault, self.radio_ok, self.radio_dirty = "", False, True
        self.linked, self.last_contact = False, board.mono_ms()
        self.reduced = False                  # the last frame's SWR was above the limit: half the level
        self.hot = False
        self.next = self.last_beacon = 0
        self.late_ms = self.fwd_w = self.rev_w = self.swr = None
        self.status_due = True
        self.started = board.mono_ms()
        try:
            with open(self.file) as f:
                self.s = check(json.loads(f.read()))
        except (OSError, ValueError):
            pass

    # -- what the server says
    def handle(self, msg):
        kind = msg["t"]
        if kind == "config":
            new = check(msg, self.s)          # ValueError: the old settings stay
            self.radio_dirty = self.radio_dirty or any(new[k] != self.s[k] for k in
                                                       ("frequency", "sf", "bw", "cr", "preamble", "net_id", "drive_dbm"))
            self.s, self.stopped, self.reduced = new, False, False
            if self.fault in ("swr", "contact"):
                self.fault = ""
            try:
                with open(self.file, "w") as f:
                    f.write(json.dumps(new))
            except OSError:
                pass
        elif kind == "call":
            target, source = msg.get("target"), msg.get("source")
            repeats = msg.get("repeats")
            if protocol.is_call(target) and protocol.is_call(source):
                left = repeats if isinstance(repeats, int) and 1 <= repeats <= 10 else self.s["call_repeats"]
                self.queue.append({"target": target.upper(), "source": source.upper(), "left": left})
                del self.queue[:-20]
        elif kind == "heard":
            calls = msg.get("calls")
            if isinstance(calls, list):
                self.heard = [c.upper() for c in calls if protocol.is_call(c)][:protocol.LIST_MAX]
        elif kind == "stop":
            self.stopped = True
            del self.queue[:]
        elif kind == "ack":
            self.confirm()
            return
        elif kind == "ota_data":
            self.chunk = msg
            return
        elif kind == "ota":
            files = msg.get("files")
            if self.ota is None and isinstance(files, list) and 0 < len(files) <= OTA_FILES_MAX and all(
                    [isinstance(f, dict) and ota_path_ok(f.get("path")) and isinstance(f.get("size"), int)
                     and 0 < f["size"] <= OTA_SIZE_MAX and isinstance(f.get("sha256"), str) and len(f["sha256"]) == 64 for f in files]):
                self.ota = {"version": str(msg.get("version"))[:24], "files": files}
            else:
                self.say({"t": "ota", "state": "failed", "detail": "not accepted"})
        self.status_due = True

    # -- what the unit says
    def state(self):
        if self.ota:
            return "updating"
        if self.fault:
            return "fault"
        if not self.s["enabled"] or self.stopped:
            return "off"
        return "ready" if self.radio_ok and self.board.now_ms() is not None else "starting"

    def airtime_hour(self, now):
        self.sent = [e for e in self.sent if e[0] > now - HOUR_MS]
        return sum([e[1] for e in self.sent])

    def status(self):
        b, now = self.board, self.board.now_ms()
        return {"t": "status", "state": self.state(), "fault": self.fault, "clock_synced": now is not None,
                "next": self.next, "last_beacon": self.last_beacon, "late_ms": self.late_ms,
                "fwd_w": self.fwd_w, "rev_w": self.rev_w, "swr": self.swr, "temp_c": b.temperature(),
                "pa_level": self.level(), "queue": self.queue, "counts": self.counts,
                "airtime_hour": self.airtime_hour(now) if now is not None else 0, "wifi_dbm": b.wifi_dbm(),
                "uptime": (b.mono_ms() - self.started) // 1000}

    def level(self):
        return self.s["pa_level"] // 2 if self.reduced else self.s["pa_level"]

    # -- the guards: called before every slot
    def guard(self):
        """Sets or clears `fault`. Returns True when this slot may be sent."""
        b, s = self.board, self.s
        temp = b.temperature()
        if temp is not None:
            if temp > s["temp_limit"]:
                self.hot = True
            elif temp < s["temp_limit"] - 10:
                self.hot = False
        silent = b.mono_ms() - self.last_contact > s["lost_contact_s"] * 1000
        if silent:
            del self.queue[:]
        was = self.fault
        if self.fault == "swr":
            pass                              # stays until the server sends its settings again
        elif not self.radio_ok:
            self.fault = "radio"
        elif b.now_ms() is None:
            self.fault = "clock"
        elif silent:
            self.fault = "contact"
        elif self.hot:
            self.fault = "temperature"
        else:
            self.fault = ""
        if was != self.fault:
            self.status_due = True
        return not self.fault and s["enabled"] and not self.stopped and not self.ota

    # -- one frame
    def send_frame(self, kind, frame):
        """Sends one frame with the PA keyed for just that long. Returns (start, forward, reflected) or raises."""
        b, length = self.board, airtime_ms(self.s, len(frame))
        fwd = rev = None
        b.led("tx", 1)
        try:
            b.pa(self.level())
            time.sleep(SETTLE_MS / 1000)
            start = b.now_ms()
            b.radio.transmit(frame, length + 1000)
            end = b.mono_ms() + length + 1500
            while True:                       # the bridge is read at least once, and the largest value kept
                f, r = b.power()
                if f is not None and (fwd is None or f > fwd):
                    fwd, rev = f, r
                flags = b.radio.irq()
                if flags & 0x201:
                    break
                if b.mono_ms() > end:
                    raise RuntimeError("the chip did not report the end of the frame")
            done = flags & 1
        finally:
            b.pa(0)
            b.radio.standby()
            b.led("tx", 0)
        if not done:
            raise RuntimeError("the chip gave up the frame")
        return start, fwd, rev

    async def slots(self):
        b = self.board
        while True:
            s = self.s
            if self.radio_dirty and s["enabled"] and not self.stopped:
                try:
                    b.radio.begin(s["frequency"], s["sf"], s["bw"], s["cr"], s["preamble"], s["net_id"], s["drive_dbm"])
                    self.radio_ok, self.radio_dirty = True, False
                except Exception as e:
                    self.radio_ok = False
                    print("radio:", e)
                self.status_due = True
            now = b.now_ms()
            if not self.guard() or now is None:
                self.next = 0
                await asyncio.sleep(1 if self.radio_ok or not s["enabled"] else 15)
                continue
            minute = now // 60000
            due = minute * 60000 + s["slot"] * protocol.SLOT_MS
            if due < now:                     # this minute's slot is over: the next one
                minute += 1
                due += 60000
            if self.next != due:
                self.next, self.status_due = due, True
            wait = due - LEAD_MS - now
            if wait > 0:                      # in short steps: settings may change meanwhile
                await asyncio.sleep(min(wait, 500) / 1000)
                continue
            budget = int(s["duty_limit"] * HOUR_MS / 100) - self.airtime_hour(now)
            frames = plan(s, minute, self.queue, self.heard, budget)
            while b.now_ms() < due - 20 - SETTLE_MS:
                await asyncio.sleep(0.01)
            while b.now_ms() < due - SETTLE_MS:       # the first frame starts on the slot, its gate voltage before
                pass
            for i, (kind, frame) in enumerate(frames):
                try:
                    start, fwd, rev = self.send_frame(kind, frame)
                except Exception as e:
                    print("frame:", e)
                    self.radio_ok, self.radio_dirty = False, True
                    break
                swr = swr_of(fwd, rev)
                self.fwd_w, self.rev_w, self.swr = fwd, rev, swr
                self.sent.append((start, airtime_ms(s, len(frame))))
                self.counts[kind] += 1
                if i == 0:
                    self.last_beacon, self.late_ms = start, start - due
                    b.flash("beacon")
                self.say({"t": "frame", "ts": start, "kind": kind, "hex": hexlify(frame),
                          "airtime": airtime_ms(s, len(frame)), "fwd_w": fwd, "swr": swr})
                if swr is not None and swr > s["swr_limit"]:
                    if self.reduced:          # still too high at half the level: off
                        self.fault = "swr"
                        break
                    self.reduced = True
                await asyncio.sleep(GAP_MS / 1000)
            self.status_due = True
            await asyncio.sleep(0.05)

    # -- the link
    def say(self, msg):
        if self.linked:
            self.out.append(msg)
            del self.out[:-20]

    async def _talk(self, ws, seal):
        last = 0
        while True:
            if self.status_due or self.board.mono_ms() - last >= STATUS_MS:
                self.status_due, last = False, self.board.mono_ms()
                self.out.append(self.status())
            while self.out:
                await ws.send(seal.write(self.out.pop(0)))
            await asyncio.sleep(0.2)

    async def link(self):
        b = self.board
        while True:
            ws = talk = None
            try:
                await b.network()
                ws = await asyncio.wait_for(WebSocket.connect(self.url), 15)
                hello = json.loads(await asyncio.wait_for(ws.recv(), 10))
                if hello.get("t") != "challenge":
                    raise OSError("no challenge")
                seal = Seal(self.key, str(hello["nonce"]))
                await ws.send(seal.write({"t": "hello", "id": self.id, "board": b.name(), "firmware": VERSION,
                                          "reset": self.boot_note or b.reset_cause()}))
                del self.out[:]
                self.linked, self.status_due = True, True
                talk = asyncio.create_task(self._talk(ws, seal))
                while True:
                    msg = seal.read(await asyncio.wait_for(ws.recv(), SILENT_MS / 1000))
                    self.last_contact = b.mono_ms()
                    try:
                        self.handle(msg)
                    except ValueError as e:
                        print("not taken:", msg.get("t"), e)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print("link:", type(e).__name__, e)
            finally:
                self.linked = False
                if talk:
                    talk.cancel()
                if ws:
                    await ws.close()
            await asyncio.sleep(10)

    # -- firmware over the link
    def confirm(self):
        """The server answered: a firmware on trial has proved itself. Its predecessor is removed."""
        self.trial = False
        if not exists(self.root + OTA_FILE):
            return
        try:
            with open(self.root + OTA_FILE) as f:
                files = json.loads(f.read()).get("files", [])
            for path in files:
                if ota_path_ok(path) and exists(self.root + path + ".old"):
                    os.remove(self.root + path + ".old")
            os.remove(self.root + OTA_FILE)
            self.say({"t": "ota", "state": "done", "detail": VERSION})
        except (OSError, ValueError) as e:
            print("confirm:", e)

    async def _fetch(self, f):
        """Fetches one file piece by piece into <path>.new and compares its SHA-256."""
        path, h, offset = f["path"], hashlib.sha256(), 0
        with open(self.root + path + ".new", "wb") as out:
            while offset < f["size"]:
                self.chunk = None
                if not self.linked:
                    raise OSError("the server is gone")
                self.say({"t": "ota_get", "path": path, "offset": offset})
                for _ in range(OTA_WAIT_S * 20):
                    c = self.chunk
                    if c and c.get("path") == path and c.get("offset") == offset:
                        break
                    await asyncio.sleep(0.05)
                else:
                    raise OSError("no data for " + path)
                data = binascii.a2b_base64(c.get("data") or "")
                if not data or offset + len(data) > f["size"]:
                    raise OSError("bad data for " + path)
                out.write(data)
                h.update(data)
                offset += len(data)
        if hexlify(h.digest()) != f["sha256"]:
            raise OSError("checksum of " + path)

    async def _update(self, ota):
        root = self.root
        await asyncio.sleep(4)                # a frame that is going out ends first
        self.say({"t": "ota", "state": "fetching", "detail": ota["version"]})
        try:
            os.mkdir(root + "hambird")
        except OSError:
            pass
        changed = [f for f in ota["files"] if file_sha(root + f["path"]) != f["sha256"]]
        try:
            for f in changed:
                await self._fetch(f)
        except Exception:
            for f in changed:
                if exists(root + f["path"] + ".new"):
                    os.remove(root + f["path"] + ".new")
            raise
        if not changed:
            self.say({"t": "ota", "state": "done", "detail": "already " + ota["version"]})
            return
        self.say({"t": "ota", "state": "checked", "detail": "%d files" % len(changed)})
        paths = [f["path"] for f in changed]
        with open(root + OTA_FILE, "w") as out:              # from here on main.py knows the way back
            out.write(json.dumps({"version": ota["version"], "files": paths, "tries": 0}))
        for path in paths:
            if exists(root + path + ".old"):
                os.remove(root + path + ".old")
            if exists(root + path):
                os.rename(root + path, root + path + ".old")
            os.rename(root + path + ".new", root + path)
        self.say({"t": "ota", "state": "restarting", "detail": ota["version"]})
        await asyncio.sleep(2)                # the report goes out first
        self.board.restart()

    async def updates(self):
        while True:
            if self.ota:
                try:
                    await self._update(self.ota)
                except Exception as e:
                    print("update:", e)
                    self.say({"t": "ota", "state": "failed", "detail": str(e)[:60]})
                self.ota = None
                self.status_due = True
            await asyncio.sleep(0.5)

    async def watch(self):
        """Clock, LEDs and the watchdog."""
        b, synced_at, blink = self.board, None, 0
        while True:
            b.feed()
            blink ^= 1
            now = b.mono_ms()
            if self.trial and now - self.started > TRIAL_MS:      # main.py counts: after three starts the old one is back
                b.pa(0)
                b.restart()
            if b.online() and (synced_at is None or now - synced_at > HOUR_MS):
                if await b.sync_time(self.ntp):
                    synced_at = now
                    self.status_due = True
                elif synced_at is None:
                    await asyncio.sleep(2)
            clock = b.now_ms() is not None
            b.led("error", 1 if self.fault and self.fault != "contact" and self.linked else blink if not self.linked else 0)
            b.led("sync", 1 if clock and self.linked else blink if not clock else 0)
            await asyncio.sleep(0.5)

    async def run(self):
        await asyncio.gather(self.slots(), self.link(), self.watch(), self.updates())
