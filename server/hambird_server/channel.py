"""How busy the channel was and how loud its audio: the carrier (squelch open) and the audio level over
time, for the timeline of the dashboard. Only numbers are kept, no audio: per SLOT_S seconds for the last
day, per hour for a year."""
from __future__ import annotations

import json
from pathlib import Path

SLOT_S = 10
SLOT_KEEP_S = 25 * 3600       # fine slots: the 24 h range and a little more
HOUR_KEEP_S = 365 * 86400
FINE_BINS = 360               # bins of the ranges up to a day: 10 s, 1 min, 4 min wide
SILENT_DB = -90.0             # no level below this is told apart


class Channel:
    def __init__(self) -> None:
        # start of a slot or of an hour -> [seconds with carrier, seconds observed, peak level in dB or None]
        self.slots: dict[int, list] = {}
        self.hours: dict[int, list] = {}
        self.path: Path | None = None
        self.busy: bool | None = None       # as sampled last, for the dashboard
        self.level: float | None = None

    def sample(self, now: float, busy: bool | None, level: float | None, seconds: float) -> None:
        """One observation that stands for `seconds`: whether the carrier was there (None: not known) and
        the audio level in dB below full scale (None: not known)."""
        self.busy, self.level = busy, level
        for store, width in ((self.slots, SLOT_S), (self.hours, 3600)):
            cell = store.setdefault(int(now // width) * width, [0.0, 0.0, None])
            if busy is not None:
                cell[1] += seconds
                if busy:
                    cell[0] += seconds
            if level is not None:
                level = max(level, SILENT_DB)
                cell[2] = level if cell[2] is None else max(cell[2], level)

    def bins(self, start: float, hours: int, step: int | None, now: float | None = None) -> dict:
        """For the timeline from `start` on: per bin the share of time with carrier (0 to 1) and the peak
        level; None where nothing was observed. `step` is the width of the long ranges, None for the short.
        A short range moved back beyond the fine slots (told by `now`) shows the values of the whole hour there."""
        fine = step is None
        if step is None:
            store, step, n = self.slots, hours * 3600 // FINE_BINS, FINE_BINS
        else:
            store, n = self.hours, hours * 3600 // step
        busy_s, seen_s, peak = [0.0] * n, [0.0] * n, [None] * n
        for ts, (b, s, p) in store.items():
            i = int((ts - start) // step)
            if 0 <= i < n:
                busy_s[i] += b
                seen_s[i] += s
                if p is not None:
                    peak[i] = p if peak[i] is None else max(peak[i], p)
        if fine and now is not None:
            for i in range(n):
                if not seen_s[i] and start + (i + 1) * step < now - SLOT_KEEP_S + 3600:
                    b, s, p = self.hours.get(int((start + i * step) // 3600) * 3600, (0.0, 0.0, None))
                    busy_s[i], seen_s[i], peak[i] = b, s, p
        return {"step": step,
                "busy": [round(min(b / s, 1.0), 3) if s else None for b, s in zip(busy_s, seen_s)],
                "level": [None if p is None else round(p, 1) for p in peak]}

    # ---- on disk ------------------------------------------------------------------------------
    def load(self, data: Path, now: float) -> None:
        self.path = data / "channel.json"
        try:
            saved = json.loads(self.path.read_text())
            for store, name, keep in ((self.slots, "slots", SLOT_KEEP_S), (self.hours, "hours", HOUR_KEEP_S)):
                for ts, (b, s, p) in (saved.get(name) or {}).items():
                    if int(ts) >= now - keep:
                        store[int(ts)] = [float(b), float(s), None if p is None else float(p)]
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def save(self, now: float) -> None:
        for store, keep in ((self.slots, SLOT_KEEP_S), (self.hours, HOUR_KEEP_S)):
            for ts in [ts for ts in store if ts < now - keep]:
                del store[ts]
        if not self.path:
            return
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({name: {str(ts): [round(b, 1), round(s, 1), p if p is None else round(p, 1)]
                                          for ts, (b, s, p) in sorted(store.items())}
                                   for name, store in (("slots", self.slots), ("hours", self.hours))}))
        tmp.replace(self.path)
