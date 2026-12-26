"""What the station recognised and which calls it raised, kept for the timeline of the dashboard:
single marks for hours, counts per interval for the week and the month. Recognitions are appended to recognitions.jsonl,
so the timeline survives a restart; entries older than KEEP_DAYS are dropped, at the start and once a day."""
from __future__ import annotations

import json
import time
from bisect import bisect_left
from pathlib import Path

KEEP_DAYS = 30            # recognitions are kept this long, in memory and on disk
PRUNE_S = 86400           # how often a running server drops what is older
MARKS_MAX = 3000          # single marks sent to the dashboard at most
RANGES = {                # hours shown -> seconds per interval; None: single marks
    1: None, 6: None, 24: None,
    7 * 24: 3600, 30 * 24: 6 * 3600,
}


class History:
    def __init__(self) -> None:
        self.recs: list[tuple] = []      # (ts, call, valid, name), oldest first
        self.calls: list[tuple] = []     # (ts, target, source)
        self.path: Path | None = None
        self.calls_path: Path | None = None
        self.pruned = 0.0                # when the old recognitions were dropped last

    # ---- on disk ------------------------------------------------------------------------------
    def load(self, data: Path, now: float | None = None) -> list[dict]:
        """Reads both files and returns the recognitions as stored, oldest first."""
        self.path = data / "recognitions.jsonl"
        self.calls_path = data / "calls.jsonl"
        self.pruned = now or time.time()
        oldest = self.pruned - KEEP_DAYS * 86400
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
        for line in _lines(data / "calls.jsonl"):
            try:
                c = json.loads(line)
                self.calls.append((float(c["ts"]), str(c["target"]), str(c["source"])))
            except (ValueError, KeyError, TypeError):
                continue
        self.recs.sort(key=lambda r: r[0])
        self.calls.sort(key=lambda c: c[0])
        return stored

    def add_recognition(self, r: dict) -> None:
        self.recs.append((float(r["ts"]), str(r["call"]), bool(r.get("valid", True)), str(r.get("name", ""))))
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(r) + "\n")
        if float(r["ts"]) - self.pruned >= PRUNE_S:
            self.prune(float(r["ts"]))

    def prune(self, now: float) -> None:
        """Drops the recognitions older than KEEP_DAYS, so a server that runs for months keeps no more
        than one that was just started."""
        self.pruned = now
        oldest = now - KEEP_DAYS * 86400
        del self.recs[:bisect_left(self.recs, (oldest,))]
        if not self.path:
            return
        kept = []
        for line in _lines(self.path):
            try:
                if float(json.loads(line)["ts"]) >= oldest:
                    kept.append(line + "\n")
            except (ValueError, KeyError, TypeError):
                continue
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("".join(kept))
        tmp.replace(self.path)

    def add_call(self, ts: float, target: str, source: str) -> None:
        self.calls.append((ts, target, source))

    def clear_recognitions(self) -> None:
        """Forgets every recognition, in memory and on disk; the timeline loses its marks with them."""
        self.recs.clear()
        if self.path:
            self.path.write_text("")

    def clear_calls(self) -> None:
        """Forgets every call, in memory and on disk."""
        self.calls.clear()
        if self.calls_path:
            self.calls_path.write_text("")

    # ---- for the dashboard --------------------------------------------------------------------
    def timeline(self, hours: int, now: float) -> dict:
        step = RANGES.get(hours)
        start = now - hours * 3600
        recs = self.recs[bisect_left(self.recs, (start,)):]
        calls = self.calls[bisect_left(self.calls, (start,)):]
        if step is None:
            return {"hours": hours, "from": start, "to": now, "total": len(recs),
                    "recs": [{"ts": t, "call": c, "valid": v, "name": n} for t, c, v, n in recs[-MARKS_MAX:]],
                    "calls": [{"ts": t, "target": a, "source": b} for t, a, b in calls[-MARKS_MAX:]]}
        n = hours * 3600 // step
        rec_bins, call_bins = [0] * n, [0] * n
        for bins, rows in ((rec_bins, recs), (call_bins, calls)):
            for row in rows:
                i = int((row[0] - start) // step)
                if 0 <= i < n:
                    bins[i] += 1
        return {"hours": hours, "from": start, "to": now, "step": step, "total": len(recs),
                "rec_bins": rec_bins, "call_bins": call_bins}


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text().splitlines()
    except OSError:
        return []
