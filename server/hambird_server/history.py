"""What the station recognised and which calls it raised, kept for the timeline of the dashboard:
single marks for hours, counts per interval for weeks and months.

Two stores, on purpose: recognitions.jsonl and calls.jsonl hold every recognition and every call with the
call signs, for KEEP_DAYS only; timeline.json holds nothing but how many there were in each hour, for COUNT_DAYS. So the long ranges
of the timeline outlive the list, without keeping who was heard."""
from __future__ import annotations

import json
import time
from bisect import bisect_left
from pathlib import Path

KEEP_DAYS = 7             # recognitions and calls are kept this long, in memory and on disk, unless set otherwise
KEEP_MAX = 365            # the longest that can be set: as long as the counts
COUNT_DAYS = 365          # the counts per hour are kept this long
SAVE_S = 60               # the counts are written at most this often; a restart rebuilds the rest
PRUNE_S = 86400           # how often a running server drops what is older
MARKS_MAX = 3000          # single marks sent to the dashboard at most
RANGES = {                # hours shown -> seconds per interval; None: single marks
    1: None, 6: None, 24: None,
    7 * 24: 3600, 30 * 24: 6 * 3600, 365 * 24: 24 * 3600,
}


class History:
    def __init__(self) -> None:
        self.recs: list[tuple] = []      # (ts, call, valid, name), oldest first
        self.calls: list[tuple] = []     # (ts, target, source)
        self.path: Path | None = None
        self.calls_path: Path | None = None
        self.keep_days = KEEP_DAYS       # from the privacy settings of the dashboard
        self.pruned = 0.0                # when the old recognitions were dropped last
        self.hours: dict[int, int] = {}  # start of an hour -> recognitions in it
        self.call_hours: dict[int, int] = {}     # start of an hour -> calls in it
        self.hours_path: Path | None = None
        self.saved = 0.0

    # ---- on disk ------------------------------------------------------------------------------
    def load(self, data: Path, now: float | None = None) -> list[dict]:
        """Reads both files and returns the recognitions as stored, oldest first."""
        self.path = data / "recognitions.jsonl"
        self.calls_path = data / "calls.jsonl"
        self.pruned = now or time.time()
        oldest = self.pruned - self.keep_days * 86400
        stored, dropped = [], 0
        for line in _lines(self.path):
            try:
                r = json.loads(line)
                ts = float(r["ts"])
                call = str(r["call"])
            except (ValueError, KeyError, TypeError):
                continue
            if ts < oldest:
                dropped += 1
                continue
            stored.append(r)
            self.recs.append((ts, call, bool(r.get("valid", True)), str(r.get("name", ""))))
        if dropped:                              # rewrite without what is too old
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r) + "\n" for r in stored))
            tmp.replace(self.path)
        first = self.pruned - COUNT_DAYS * 86400
        kept, dropped, fresh_calls = [], 0, {}
        for line in _lines(self.calls_path):
            try:
                c = json.loads(line)
                ts = float(c["ts"])
                call = (ts, str(c["target"]), str(c["source"]))
            except (ValueError, KeyError, TypeError):
                continue
            if ts >= first:                      # counted before it is dropped: the timeline keeps the number
                fresh_calls[_hour(ts)] = fresh_calls.get(_hour(ts), 0) + 1
            if ts < oldest:
                dropped += 1
                continue
            kept.append(line + "\n")
            self.calls.append(call)
        if dropped:
            tmp = self.calls_path.with_suffix(".tmp")
            tmp.write_text("".join(kept))
            tmp.replace(self.calls_path)
        self.recs.sort(key=lambda r: r[0])
        self.calls.sort(key=lambda c: c[0])
        self.hours_path = data / "timeline.json"
        try:
            saved = json.loads(self.hours_path.read_text())
            both = [saved.get("recs") or {}, saved.get("calls") or {}]
            self.hours, self.call_hours = ({int(h): int(n) for h, n in part.items() if int(h) >= first and int(n) > 0}
                                           for part in both)
        except (OSError, ValueError, TypeError, AttributeError):
            self.hours, self.call_hours = {}, {}
        for h, n in fresh_calls.items():
            self.call_hours[h] = max(self.call_hours.get(h, 0), n)
        # what the list still holds counts at least as much as what was written: the file may be a minute behind
        fresh: dict[int, int] = {}
        for ts, *_ in self.recs:
            fresh[_hour(ts)] = fresh.get(_hour(ts), 0) + 1
        for h, n in fresh.items():
            self.hours[h] = max(self.hours.get(h, 0), n)
        self.save_hours()
        return stored

    def save_hours(self) -> None:
        if not self.hours_path:
            return
        tmp = self.hours_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"recs": {str(h): n for h, n in sorted(self.hours.items())},
                                   "calls": {str(h): n for h, n in sorted(self.call_hours.items())}}))
        tmp.replace(self.hours_path)

    def add_recognition(self, r: dict) -> None:
        self.recs.append((float(r["ts"]), str(r["call"]), bool(r.get("valid", True)), str(r.get("name", ""))))
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(r) + "\n")
        ts = float(r["ts"])
        self.hours[_hour(ts)] = self.hours.get(_hour(ts), 0) + 1
        if ts - self.pruned >= PRUNE_S:
            self.prune(ts)
        elif abs(ts - self.saved) >= SAVE_S:
            self.saved = ts
            self.save_hours()

    def prune(self, now: float) -> None:
        """Drops the recognitions and calls older than KEEP_DAYS and the counts older than COUNT_DAYS, so a
        server that runs for months keeps no more than one that was just started."""
        self.pruned = self.saved = now
        first = now - COUNT_DAYS * 86400
        self.hours = {h: n for h, n in self.hours.items() if h >= first}
        self.call_hours = {h: n for h, n in self.call_hours.items() if h >= first}
        self.save_hours()
        oldest = now - self.keep_days * 86400
        del self.recs[:bisect_left(self.recs, (oldest,))]
        del self.calls[:bisect_left(self.calls, (oldest,))]
        for path in (self.path, self.calls_path):
            if not path:
                continue
            kept = []
            for line in _lines(path):
                try:
                    if float(json.loads(line)["ts"]) >= oldest:
                        kept.append(line + "\n")
                except (ValueError, KeyError, TypeError):
                    continue
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(kept))
            tmp.replace(path)

    def add_call(self, ts: float, target: str, source: str) -> None:
        self.calls.append((ts, target, source))
        self.call_hours[_hour(ts)] = self.call_hours.get(_hour(ts), 0) + 1
        self.saved = ts
        self.save_hours()

    def clear_recognitions(self) -> None:
        """Forgets every recognition, in memory and on disk. The timeline loses its single marks with
        them; the counts per hour stay, they name nobody."""
        self.recs.clear()
        if self.path:
            self.path.write_text("")
        self.save_hours()

    def clear_calls(self) -> None:
        """Forgets every call, in memory and on disk. The counts per hour stay, as for the recognitions."""
        self.calls.clear()
        if self.calls_path:
            self.calls_path.write_text("")
        self.save_hours()

    # ---- for the dashboard --------------------------------------------------------------------
    def timeline(self, hours: int, now: float, end: float | None = None) -> dict:
        """The range of `hours` that ends at `end`, or at `now` without one. `oldest` tells the dashboard
        how far back this range can be moved: as far as the marks or the counts are kept."""
        step = RANGES.get(hours)
        live = end is None or end >= now
        to = now if live else end
        start = to - hours * 3600
        oldest = now - (self.keep_days if step is None else COUNT_DAYS) * 86400
        recs = self.recs[bisect_left(self.recs, (start,)):None if live else bisect_left(self.recs, (to,))]
        calls = self.calls[bisect_left(self.calls, (start,)):None if live else bisect_left(self.calls, (to,))]
        if step is None:
            return {"hours": hours, "from": start, "to": to, "live": live, "oldest": oldest, "total": len(recs),
                    "recs": [{"ts": t, "call": c, "valid": v, "name": n} for t, c, v, n in recs[-MARKS_MAX:]],
                    "calls": [{"ts": t, "target": a, "source": b} for t, a, b in calls[-MARKS_MAX:]]}
        n = hours * 3600 // step
        rec_bins, call_bins = [0] * n, [0] * n
        for h, count in self.hours.items():      # the recognitions from the counts per hour
            i = int((h - start) // step)
            if 0 <= i < n:
                rec_bins[i] += count
        for h, count in self.call_hours.items():
            i = int((h - start) // step)
            if 0 <= i < n:
                call_bins[i] += count
        return {"hours": hours, "from": start, "to": to, "live": live, "oldest": oldest, "step": step, "total": sum(rec_bins),
                "rec_bins": rec_bins, "call_bins": call_bins}


def _hour(ts: float) -> int:
    return int(ts // 3600) * 3600


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text().splitlines()
    except OSError:
        return []
