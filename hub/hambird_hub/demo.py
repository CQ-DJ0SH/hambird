"""A call sign for a review of the app, with made-up data.

Whoever reviews the app for a store has no call sign in the register and no repeater within reach. If
HAMBIRD_HUB_REVIEW_CALL names a call sign, an app that registers with it is let in without the register
and is shown a station, calls and stations heard that are invented here. It is kept apart from everything
real: it is not stored, not counted, not reported to the station, receives nothing the station says and
can ask for no names from the register. Unset, which is the default, there is no such call sign.

Pick one that is not assigned to anybody: a holder of that call sign would get this page instead of calls.
"""
from __future__ import annotations

import hashlib
import hmac
import os

REVIEW_CALL = os.environ.get("HAMBIRD_HUB_REVIEW_CALL", "").upper().strip()
NAME = "Review"

# what the app shows as the station: plainly not a repeater
STATUS = {"online": True, "listening": True, "repeater": "DEMO", "frequency": "439.000"}

# the same invented stations as in the screenshots of the project
STATIONS = {"DO7MNO": ("Dora", "E"), "DK5XYZ": ("Anna", "N"), "DG3TUV": ("Petra", "A"),
            "DB2QRS": ("Karl-Heinz", "A"), "DF4GHI": ("Jürgen", "E")}
# hours after midnight UTC of today (negative: yesterday), caller, how sure the recognition was. Fixed
# times of day and not "minutes ago": an app that connects again gets the same entries, not new ones.
CALLS = ((-27.5, "DK5XYZ", 0.91), (-6.2, "DG3TUV", 0.78), (-2.4, "DK5XYZ", 0.91), (6.3, "DO7MNO", 0.95),
         (11.6, "DG3TUV", 0.78), (16.1, "DK5XYZ", 0.91), (19.4, "DO7MNO", 0.95))
HEARD = ((-5.9, "DF4GHI", 0.93), (-3.1, "DB2QRS", 0.90), (-2.4, "DK5XYZ", 0.93), (-1.2, "DG3TUV", 0.78),
         (-0.4, "DO7MNO", 0.87))


def is_review(call: str) -> bool:
    return bool(REVIEW_CALL) and call == REVIEW_CALL


def token(salt: str) -> str:
    """The one token of the review call sign. Nothing is stored for it, so it is derived from the
    secret of this hub's database and survives a restart."""
    return "review-" + hashlib.sha256((salt + "review" + REVIEW_CALL).encode()).hexdigest()


def is_token(value: str, salt: str) -> bool:
    return bool(REVIEW_CALL) and hmac.compare_digest(value.encode(), token(salt).encode())


def hello(now: float) -> dict:
    """What a real app gets on connecting. The times follow the day, so the lists never look old, and leave
    out what would lie in the future."""
    midnight = now - now % 86400
    calls = [{"ts": midnight + h * 3600, "target": REVIEW_CALL, "source": c, "source_name": STATIONS[c][0], "conf": conf,
              "cls": STATIONS[c][1]} for h, c, conf in reversed(CALLS) if midnight + h * 3600 <= now]
    heard = [{"call": c, "last": midnight + h * 3600, "conf": conf, "cls": STATIONS[c][1], "name": STATIONS[c][0]}
             for h, c, conf in reversed(HEARD)]
    return {"t": "hello", "call": REVIEW_CALL, "name": NAME, **STATUS, "calls": calls, "heard": heard}


def name_of(call: str) -> dict:
    return {"call": call, "known": call in STATIONS, "name": STATIONS[call][0] if call in STATIONS else ""}
