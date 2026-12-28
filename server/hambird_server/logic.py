"""Turns single call sign recognitions into the two things HamBird transmits: calls and the list
of stations heard. No I/O in here, so it can be tested without a radio.

tmv71-remote reports call signs, not "A calls B". A call is therefore inferred:
two different valid call signs within PAIR_WINDOW_S, at least one of them a subscriber.
A current tmv71-remote reports every call sign of an utterance in the order spoken ("over"
messages), the station's own included; an older one only the station it shows on its contact
card, one per utterance and never its own, which hardly ever makes a pair (see from_message).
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


APP_CONF_MIN = 0.5        # the apps are never shown a confidence below this


def app_conf(conf: float) -> float:
    """The confidence as the hub and the apps get it. The value says how far the alternatives of the
    recognition agree, and a call that was taken is often right with little agreement, so a low figure
    would read as worse than it is: the apps see at least APP_CONF_MIN. 0 stays 0: nothing known. The
    dashboard and the files keep the value as measured."""
    return round(max(conf, APP_CONF_MIN), 2) if conf > 0 else 0.0


@dataclass
class Recognition:
    ts: float
    call: str
    conf: float = 0.0
    valid: bool = True
    name: str = ""
    city: str = ""


def from_message(m: dict, now: float, overs: bool) -> list[Recognition]:
    """The recognitions one message of tmv71-remote carries. With `overs` the source has said
    that it sends "over" messages; its "callsign" messages then repeat part of them and are skipped."""
    t = m.get("t")
    if t == "over":
        items = [c for c in m.get("calls") or [] if isinstance(c, dict) and c.get("call")]
    elif t == "callsign" and m.get("call") and not overs:
        items = [m]
    else:
        return []
    # the order spoken is kept by time stamps a millisecond apart
    return [Recognition(now + i / 1000, str(c["call"]), float(c.get("conf") or 0), bool(c.get("valid", True)),
                        c.get("name") or "", c.get("city") or "") for i, c in enumerate(items)]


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

    def clear(self, which: str) -> None:
        """Empties one list of the dashboard: "recognitions", "heard" or "calls". Nothing that is cleared
        can pair with the next recognition, so no call is raised from what was just deleted."""
        if which == "recognitions":
            self.feed.clear()
        elif which == "heard":
            self.heard.clear()
        elif which == "calls":
            self.calls.clear()
        else:
            raise ValueError(which)
        self._previous = None

    def forget_before(self, ts: float) -> None:
        """Drops recognitions and calls older than ts from the lists shown; both are newest first."""
        for kept in (self.feed, self.calls):
            while kept and kept[-1].ts < ts:
                kept.pop()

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
            # locked_until: the same pair raises no call again before this time (0: no lock from this call)
            "calls": [{**asdict(c), "locked_until": c.ts + CALL_REPEAT_S if self._paged.get((c.target, c.source)) == c.ts else 0}
                      for c in self.calls],
            "broadcast_frame": self.broadcast_frame(),
            "stations": len(self.heard),
        }
