"""Link from the station to the public HamBird hub (svr.hambird.de). The station connects
outwards, so nothing has to be opened in its network. It reports its state, the stations
heard and the calls, and receives the call signs registered through the app. The hub keeps no
register of its own: it asks the station whether a call sign exists, and every name it passes on
comes from here."""
from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from typing import Callable

import websockets

log = logging.getLogger("hambird.uplink")


class Uplink:
    def __init__(self, url: str, key: str, on_subscribers: Callable[[set], None],
                 on_lookup: Callable[[str], dict] = lambda call: {}) -> None:
        self.url, self.key, self.on_subscribers, self.on_lookup = url, key, on_subscribers, on_lookup
        self.presence: dict = {}        # call sign -> "online", "push" or "offline": can its app be reached?
        self.seen: dict = {}            # call sign -> when its app was last connected
        self.on_presence: Callable[[], None] = lambda: None
        self._names: dict = {}
        self._sent_names = None
        self.connected = False
        self.error = ""
        self._status: dict = {}
        self._heard: list = []
        self._calls: deque = deque(maxlen=50)      # calls wait here while the link is down
        self._removals: deque = deque(maxlen=50)   # registrations the operator deleted in the dashboard
        self._wake = asyncio.Event()
        self._sent_status = self._sent_heard = None

    @property
    def configured(self) -> bool:
        return bool(self.url and self.key)

    def report(self, status: dict, heard: list, names: dict) -> None:
        """names: the names of the registered call signs, as the apps may show them."""
        self._status, self._heard, self._names = status, heard, names
        self._wake.set()

    def call(self, call: dict) -> None:
        self._calls.append(call)
        self._wake.set()

    def unregister(self, call: str) -> None:
        """Tells the hub to delete the registration of a call sign, with all its devices."""
        self._removals.append(call)
        self._wake.set()

    async def _send(self, ws) -> None:
        while True:
            if self._status != self._sent_status:
                self._sent_status = dict(self._status)
                await ws.send(json.dumps({"t": "status", **self._sent_status}))
            if self._heard != self._sent_heard:
                self._sent_heard = list(self._heard)
                await ws.send(json.dumps({"t": "heard", "list": self._sent_heard}))
            if self._names != self._sent_names:
                self._sent_names = dict(self._names)
                await ws.send(json.dumps({"t": "names", "names": self._sent_names}))
            while self._removals:
                await ws.send(json.dumps({"t": "unregister", "call": self._removals[0]}))
                self._removals.popleft()
            while self._calls:
                await ws.send(json.dumps({"t": "call", **self._calls[0]}))
                self._calls.popleft()
            self._wake.clear()
            await self._wake.wait()

    async def run(self) -> None:
        while self.configured:
            try:
                async with websockets.connect(self.url, additional_headers={"Authorization": "Bearer " + self.key},
                                              open_timeout=10, ping_interval=20) as ws:
                    self.connected, self.error = True, ""
                    self._sent_status = self._sent_heard = self._sent_names = None
                    sender = asyncio.create_task(self._send(ws))
                    try:
                        async for raw in ws:
                            m = json.loads(raw)
                            if m.get("t") == "subscribers":
                                self.on_subscribers({str(c).upper() for c in m.get("calls", [])})
                            elif m.get("t") == "presence" and isinstance(m.get("apps"), dict):
                                self.presence = {str(c).upper(): s for c, s in m["apps"].items()
                                                 if s in ("online", "push", "offline")}
                                seen = m.get("seen") if isinstance(m.get("seen"), dict) else {}
                                self.seen = {str(c).upper(): float(t) for c, t in seen.items()
                                             if isinstance(t, (int, float))}
                                self.on_presence()
                            elif m.get("t") == "lookup":      # somebody registers: is this call sign in the register?
                                await ws.send(json.dumps({"t": "lookup", "id": m.get("id"),
                                                          **self.on_lookup(str(m.get("call", "")).upper())}))
                    finally:
                        sender.cancel()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 - any failure means: wait and connect again
                self.error = f"{type(e).__name__}: {e}"[:200]
            self.connected, self.presence, self.seen = False, {}, {}
            self.on_subscribers(None)
            await asyncio.sleep(10)
