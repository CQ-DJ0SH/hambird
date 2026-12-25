"""Turns single call sign recognitions into the two things HamBird transmits: calls and the list
of stations heard. No I/O in here, so it can be tested without a radio.

tmv71-remote reports one call sign at a time, not "A calls B". A call is therefore inferred:
two different valid call signs within PAIR_WINDOW_S, at least one of them a subscriber.
  - exactly one is a subscriber: that one is the target, the other the source
  - both are subscribers: the one spoken first is the target ("DJ0SH from DL1ABC")
This is a heuristic and will page on some ordinary overs; it is marked as such in the dashboard.
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field

from . import protocol

PAIR_WINDOW_S = 20        # two call signs this close together belong to one over
CALL_REPEAT_S = 300       # the same target/source pair is not paged again within this time
FEED_MAX = 300
CALLS_MAX = 100


@dataclass
class Recognition:
    ts: float
    call: str
    conf: float = 0.0
    valid: bool = True
    name: str = ""
    city: str = ""


@dataclass
class Heard:
    call: str
    first: float
    last: float
    count: int = 1
    name: str = ""
    city: str = ""
    subscriber: bool = False
    conf: float = 0.0         # confidence of the latest recognition, 0 to 1


@dataclass
class Call:
    ts: float
    target: str
    source: str
    source_name: str = ""
    frame: str = ""           # the call frame as hex, as the transmitter would send it
    conf: float = 0.0         # the weaker of the two recognitions the call was inferred from


@dataclass
class State:
    subscribers: set[str] = field(default_factory=set)
    sender: int = 1
    heard: dict[str, Heard] = field(default_factory=dict)
    feed: deque = field(default_factory=lambda: deque(maxlen=FEED_MAX))
    calls: deque = field(default_factory=lambda: deque(maxlen=CALLS_MAX))
    _previous: Recognition | None = None
    _paged: dict[tuple[str, str], float] = field(default_factory=dict)

    def recognise(self, r: Recognition) -> Call | None:
        """Takes one recognition, returns the call it completes, if any."""
        r.call = r.call.upper().strip()
        self.feed.appendleft(r)
        if not r.valid or not protocol.is_call(r.call):
            return None
        h = self.heard.get(r.call)
        if h:
            h.last, h.count, h.conf = r.ts, h.count + 1, r.conf
            h.name, h.city = r.name or h.name, r.city or h.city
        else:
            self.heard[r.call] = Heard(r.call, r.ts, r.ts, 1, r.name, r.city, conf=r.conf)
        prev, self._previous = self._previous, r
        if not prev or prev.call == r.call or r.ts - prev.ts > PAIR_WINDOW_S:
            return None
        first_sub, second_sub = prev.call in self.subscribers, r.call in self.subscribers
        if not first_sub and not second_sub:
            return None
        target, source = (prev, r) if first_sub else (r, prev)
        key = (target.call, source.call)
        if r.ts - self._paged.get(key, -1e12) < CALL_REPEAT_S:
            return None
        self._paged[key] = r.ts
        self._previous = None      # a third call sign must not pair with the second again
        c = Call(r.ts, target.call, source.call, source.name,
                 protocol.build_call(self.sender, 0, target.call, source.call).hex(), min(target.conf, source.conf))
        self.calls.appendleft(c)
        return c

    def heard_list(self) -> list[Heard]:
        """The stations heard last, newest first: what a broadcast frame carries."""
        out = sorted(self.heard.values(), key=lambda h: h.last, reverse=True)[:protocol.LIST_MAX]
        for h in out:
            h.subscriber = h.call in self.subscribers
        return out

    def broadcast_frame(self) -> str:
        calls = [h.call for h in self.heard_list()]
        return protocol.build_broadcast(self.sender, 0, calls).hex() if calls else ""

    def snapshot(self) -> dict:
        return {
            "subscribers": sorted(self.subscribers),
            "heard": [asdict(h) for h in self.heard_list()],
            "feed": [asdict(r) for r in self.feed],
            "calls": [asdict(c) for c in self.calls],
            "broadcast_frame": self.broadcast_frame(),
            "stations": len(self.heard),
        }
