"""The HamBird transmitter: sends the beacon of every minute, the calls and the list of stations heard as
LoRa frames, in the time slot of this station, and listens in between. The radio is an SX1262/SX1268 on the
Pi's SPI bus (sx1262.py). What goes out is planned in plan(), without any I/O, so it can be tested.

Calls go out here in addition to the hub and the apps, not instead of them.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque

from . import protocol
from .sx1262 import BANDWIDTHS, DEFAULT_PINS, IRQ_CRC_ERR, IRQ_HEADER_ERR, IRQ_RX_DONE, IRQ_TIMEOUT, IRQ_TX_DONE, SX1262

log = logging.getLogger("hambird.lora")

# What the protocol on hambird.de names: SF9, 125 kHz, CR 4/5, 8 preamble symbols, net ID 0x2B. Its frequency is
# 434.900 MHz; the value here is the one for tests with an 868 MHz board, inside 869.40 to 869.65 MHz.
DEFAULTS = {"enabled": False, "transmit": True, "listen": False, "frequency": 869525000, "sf": 9, "bw": 125000, "cr": 5,
            "preamble": 8, "net_id": 0x2B, "power": 14, "sender": 1, "slot": 0, "beacon": True, "call_repeats": 3,
            "broadcast_min": 10, "duty_limit": 10.0, **DEFAULT_PINS}
PROTOCOL_FREQUENCY = 434900000
GAP_S = 0.03                      # pause between two frames of a slot
LEAD_S = 0.4                      # this long before the slot the receiver is closed and the frames are built
LOG_MAX = 60
NOISE_EVERY_S, NOISE_KEPT = 10, 180        # the noise level of half an hour
GRAPH_MIN = 30                              # minutes of airtime the dashboard draws
HOUR = 3600


def check(s: dict) -> dict:
    """Settings as they are used: every value of the right type and inside its range. Raises ValueError with
    the name of the first value that is not."""
    out = {**DEFAULTS, **{k: v for k, v in s.items() if k in DEFAULTS}}

    def number(key, low, high, kind=int):
        v = out[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high or (kind is int and v != int(v)):
            raise ValueError(f"{key}: {low} to {high}")
        out[key] = kind(v)

    for key in ("enabled", "transmit", "listen", "beacon", "dio2_rf"):
        if not isinstance(out[key], bool):
            raise ValueError(f"{key}: true or false")
    number("frequency", 150000000, 960000000)
    number("sf", 5, 12)
    number("cr", 5, 8)
    number("preamble", 6, 64)
    number("net_id", 0, 255)
    number("power", -9, 22)
    number("sender", 0, 15)
    number("slot", 0, 15)
    number("call_repeats", 1, 10)
    number("broadcast_min", 0, 1440)
    number("duty_limit", 0.1, 100, float)
    number("spi_bus", 0, 6)
    number("spi_device", 0, 3)
    number("tcxo", 0, 3.3, float)
    for key in ("cs", "reset", "busy", "txen", "rxen"):
        number(key, -1, 53)
    if out["bw"] not in BANDWIDTHS:
        raise ValueError("bw: one of " + ", ".join(str(b) for b in sorted(BANDWIDTHS)))
    chip = out["gpio_chip"]
    if not isinstance(chip, str) or not chip.startswith("/dev/gpiochip") or not chip[13:].isdigit():
        raise ValueError("gpio_chip: /dev/gpiochipN")
    return out


def airtime(s: dict, n: int) -> float:
    return protocol.airtime(n, s["sf"], s["bw"], s["cr"], s["preamble"])


def plan(s: dict, minute: int, queue: list, heard: list, budget_s: float) -> list[tuple[str, bytes]]:
    """The frames of one minute, in the order sent: the beacon, the calls that wait, the broadcast when it is
    due. `queue` holds dicts with target, source and left (minutes to go) and is counted down here; `budget_s`
    is the airtime the duty limit still allows. Everything has to fit into the slot of 3.75 s; what does not
    fit or is not allowed waits for the next minute. Without the beacon nothing is sent: receivers only listen
    behind it."""
    if not s["beacon"]:
        return []
    room = min(protocol.SLOT_S - 0.25, budget_s) - airtime(s, 7)
    if room < 0:
        return []
    frames, announce = [], 0
    for item in queue:
        frame = protocol.build_call(s["sender"], s["slot"], item["target"], item["source"])
        cost = airtime(s, len(frame)) + GAP_S
        if item["left"] > 0 and cost <= room:
            room -= cost
            item["left"] -= 1
            frames.append(("call", frame))
            announce |= protocol.ANNOUNCE_CALL
    queue[:] = [item for item in queue if item["left"] > 0]
    if s["broadcast_min"] and heard and minute % s["broadcast_min"] == 0:
        frame = protocol.build_broadcast(s["sender"], s["slot"], heard)
        if airtime(s, len(frame)) + GAP_S <= room:
            frames.append(("broadcast", frame))
            announce |= protocol.ANNOUNCE_BROADCAST
    return [("beacon", protocol.build_beacon(s["sender"], s["slot"], minute, announce)), *frames]


def clock_synced() -> bool | None:
    """Whether the system clock follows a time server, as systemd-timesyncd says; None if that cannot be told."""
    if not os.path.isdir("/run/systemd/timesync"):
        return None
    return os.path.exists("/run/systemd/timesync/synchronized")


class Lora:
    """Owns the radio in a thread of its own. The server hands it calls (call()) and the list of stations
    heard (heard), reads `status` and `frames` for the dashboard, and is told through on_change when they change."""

    def __init__(self, on_change=lambda: None, driver=SX1262) -> None:
        self.settings = dict(DEFAULTS)
        self.on_change, self.driver = on_change, driver
        self.heard: list[str] = []
        self.queue: list[dict] = []
        self.frames: deque = deque(maxlen=LOG_MAX)       # newest first
        self.sent: deque = deque()                       # (time, airtime, kind) of the last hour, for the duty cycle
        self.noise_log: deque = deque(maxlen=NOISE_KEPT)  # (time, dBm) every NOISE_EVERY_S, for the graph
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.stop = threading.Event()
        self.status = self._fresh()

    def _fresh(self) -> dict:
        return {"state": "off", "error": "", "chip": "", "mode": "", "device_errors": 0, "next": 0.0, "last_beacon": 0.0,
                "late_ms": None, "noise": None, "counts": {"beacon": 0, "call": 0, "broadcast": 0, "rx": 0, "rx_bad": 0},
                "skipped": "", "since": 0.0}

    # -- called by the server
    def configure(self, settings: dict) -> None:
        """Takes new settings and starts the radio with them, or stops it."""
        self.shutdown()
        self.settings = check(settings)
        self.status = self._fresh()
        self.noise_log.clear()
        if self.settings["enabled"]:
            self.status["state"] = "starting"
            self.stop = threading.Event()
            self.thread = threading.Thread(target=self._run, args=(self.stop,), name="lora", daemon=True)
            self.thread.start()

    def shutdown(self) -> None:
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=8)
            self.thread = None

    def call(self, target: str, source: str, repeats: int | None = None) -> None:
        """A call to send: in the next slot and repeated in the minutes after it."""
        with self.lock:
            self.queue.append({"target": target, "source": source, "left": repeats or self.settings["call_repeats"]})
            del self.queue[:-20]

    def airtime_hour(self, now: float) -> float:
        while self.sent and self.sent[0][0] < now - HOUR:
            self.sent.popleft()
        return sum(e[1] for e in self.sent)

    def minutes(self, now: float) -> list:
        """Airtime of each of the last GRAPH_MIN minutes in ms, oldest first: [start, beacon, call, broadcast]."""
        first = int(now // 60) - GRAPH_MIN + 1
        out = [[(first + i) * 60, 0, 0, 0] for i in range(GRAPH_MIN)]
        for ts, length, kind in list(self.sent):
            i = int(ts // 60) - first
            if 0 <= i < GRAPH_MIN:
                out[i][("beacon", "call", "broadcast").index(kind) + 1] += round(length * 1000)
        return out

    def snapshot(self) -> dict:
        s, now = self.settings, time.time()
        used = self.airtime_hour(now)
        with self.lock:
            queue = [dict(q) for q in self.queue]
        return {"settings": s, **self.status, "queue": queue, "frames": list(self.frames),
                "airtime_hour": round(used, 2), "minutes": self.minutes(now), "noise_log": [list(n) for n in self.noise_log], "duty": round(used / HOUR * 100, 3),
                "airtimes": {"beacon": round(airtime(s, 7), 4), "call": round(airtime(s, 14), 4),
                             "broadcast": round(airtime(s, 3 + 6 * protocol.LIST_MAX), 4),
                             "symbol_ms": round((1 << s["sf"]) / s["bw"] * 1000, 3)},
                "slot_second": s["slot"] * protocol.SLOT_S, "clock_synced": clock_synced(),
                "protocol_frequency": PROTOCOL_FREQUENCY, "sync": "%02x%02x" % ((s["net_id"] & 0xF0) | 4, ((s["net_id"] & 15) << 4) | 4)}

    # -- the radio thread
    def _note(self, direction: str, data: bytes, ts: float | None = None, **more) -> None:
        self.frames.appendleft({"ts": ts or time.time(), "dir": direction, "bytes": len(data), "hex": data.hex(),
                                "airtime": round(airtime(self.settings, len(data)), 4), **more})

    def _run(self, stop: threading.Event) -> None:
        s, st = self.settings, self.status
        while not stop.is_set():
            radio = None
            try:
                radio = self.driver({k: s[k] for k in DEFAULT_PINS})
                st["chip"] = radio.begin(s["frequency"], s["sf"], s["bw"], s["cr"], s["preamble"], s["net_id"], s["power"])
                st.update(state="ready", error="", since=time.time())
                log.info("radio ready: %s, %.3f MHz, SF%d, %d Hz", st["chip"], s["frequency"] / 1e6, s["sf"], s["bw"])
                self.on_change()
                self._work(radio, stop)
            except Exception as e:  # noqa: BLE001 - shown in the dashboard, then tried again
                st.update(state="error", error=f"{type(e).__name__}: {e}"[:200], mode="")
                log.warning("radio: %s", st["error"])
                self.on_change()
            finally:
                if radio:
                    try:
                        radio.close()
                    except Exception:  # noqa: BLE001
                        pass
            stop.wait(15)
        st.update(state="off", mode="")

    def _work(self, radio, stop: threading.Event) -> None:
        s, st = self.settings, self.status
        listening = False
        last_noise = 0.0
        while not stop.is_set():
            now = time.time()
            minute = int(now // 60)
            due = minute * 60 + s["slot"] * protocol.SLOT_S
            if due - LEAD_S < now:                       # this minute's slot is over or too close: the next one
                minute += 1
                due += 60
            st["next"] = due
            # until shortly before the slot: listen
            while not stop.is_set() and time.time() < due - LEAD_S:
                if s["listen"]:
                    if not listening:
                        radio.receive()
                        listening = True
                    flags = radio.irq()
                    if flags & (IRQ_RX_DONE | IRQ_HEADER_ERR | IRQ_CRC_ERR | IRQ_TIMEOUT):
                        self._received(radio, flags)
                        listening = False
                    elif time.time() - last_noise >= 2 and not flags:
                        last_noise = time.time()
                        level = radio.rssi()
                        st["noise"] = level if st["noise"] is None else round(st["noise"] * .8 + level * .2, 1)
                        if not self.noise_log or last_noise - self.noise_log[-1][0] >= NOISE_EVERY_S:
                            self.noise_log.append((round(last_noise), st["noise"]))
                        st.update(mode=radio.status()["mode"], device_errors=radio.errors())
                elif time.time() - last_noise >= 5:
                    last_noise = time.time()
                    st.update(mode=radio.status()["mode"], device_errors=radio.errors(), noise=None)
                stop.wait(0.05)
            if stop.is_set():
                return
            listening = False
            radio.standby()
            budget = s["duty_limit"] / 100 * HOUR - self.airtime_hour(time.time())
            with self.lock:
                frames = plan(s, minute, self.queue, list(self.heard), budget) if s["transmit"] else []
            st["skipped"] = "" if frames or not s["transmit"] or not s["beacon"] else "duty limit reached"
            while time.time() < due - 0.002:             # the last milliseconds are waited out exactly
                time.sleep(max(0.0, min(0.01, due - 0.002 - time.time())))
            for i, (kind, frame) in enumerate(frames):
                start = time.time()
                length = airtime(s, len(frame))
                radio.transmit(frame, length + 1)
                end = time.monotonic() + length + 1.5
                while not radio.irq() & (IRQ_TX_DONE | IRQ_TIMEOUT):
                    if time.monotonic() > end:
                        raise RuntimeError("the chip did not report the end of the frame")
                    time.sleep(0.004)
                done = bool(radio.irq() & IRQ_TX_DONE)
                radio.standby()
                if not done:
                    raise RuntimeError("the chip gave up the frame: transmit timeout")
                if i == 0:
                    st.update(last_beacon=start, late_ms=round((start - due) * 1000, 1))
                self.sent.append((start, length, kind))
                st["counts"][kind] += 1
                self._note("tx", frame, start, **protocol.describe(frame))
                time.sleep(GAP_S)
            st.update(mode=radio.status()["mode"], device_errors=radio.errors())
            self.on_change()

    def _received(self, radio, flags: int) -> None:
        st = self.status
        if flags & IRQ_RX_DONE and not flags & (IRQ_CRC_ERR | IRQ_HEADER_ERR):
            data, rssi, snr = radio.read_packet()
            st["counts"]["rx"] += 1
            self._note("rx", data, rssi=rssi, snr=snr, **protocol.describe(data))
            self.on_change()
        elif flags & (IRQ_CRC_ERR | IRQ_HEADER_ERR):
            st["counts"]["rx_bad"] += 1
        radio.clear_irq()


class Fake:
    """Stands in for the chip where there is none: for the tests and for looking at the dashboard on a desk
    (HAMBIRD_LORA_FAKE=1). Frames "sent" are done at once; nothing is ever received."""
    sent: list = []

    def __init__(self, pins: dict) -> None:
        self.busy = False

    def begin(self, *a) -> str:
        return "simulated radio"

    def transmit(self, data: bytes, timeout_s: float) -> None:
        Fake.sent.append(bytes(data))
        self.busy = True

    def irq(self) -> int:
        return IRQ_TX_DONE if self.busy else 0

    def standby(self) -> None:
        self.busy = False

    def status(self) -> dict:
        return {"mode": "standby"}

    def rssi(self) -> float:
        return -104.0

    def errors(self) -> int:
        return 0

    def receive(self) -> None: pass
    def clear_irq(self) -> None: pass
    def close(self) -> None: pass
