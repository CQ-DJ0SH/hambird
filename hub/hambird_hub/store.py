"""What the hub keeps on disk, in one SQLite file: the registered devices, the calls of the
last days and the numbers for the public status. Call signs heard are kept as salted hashes
only, enough to count how many different ones there were."""
from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
from typing import Optional

MAX_DEVICES = 5000            # registrations in total
MAX_DEVICES_PER_CALL = 5      # phones per call sign
DEVICE_IDLE_DAYS = 180        # a registration not used for this long is removed
CALL_KEEP_HOURS = 24      # calls stay this long for an app that was not connected, then they are deleted

# Ordinary amateur radio call signs: prefix, digit, suffix. No portable suffixes.
CALL_RE = re.compile(r"^(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}$")


def is_call(call: str) -> bool:
    return 3 <= len(call) <= 9 and bool(CALL_RE.match(call))


class LimitReached(Exception):
    pass


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Store:
    def __init__(self, path: str) -> None:
        # All access happens on the event loop; the flag only lets the tests look into the file
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS devices (token TEXT PRIMARY KEY, call TEXT NOT NULL, created REAL, seen REAL);
            CREATE INDEX IF NOT EXISTS devices_call ON devices (call);
            CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY, ts REAL, target TEXT, source TEXT, source_name TEXT);
            CREATE INDEX IF NOT EXISTS calls_target ON calls (target, ts);
            CREATE TABLE IF NOT EXISTS heard (hash TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS names (call TEXT PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS push (device TEXT PRIMARY KEY, apns TEXT NOT NULL, sandbox INTEGER NOT NULL);
        """)
        if "conf" not in [r[1] for r in self.db.execute("PRAGMA table_info(calls)")]:
            self.db.execute("ALTER TABLE calls ADD COLUMN conf REAL DEFAULT 0")      # added later: confidence of the recognition
        if "cls" not in [r[1] for r in self.db.execute("PRAGMA table_info(calls)")]:
            self.db.execute("ALTER TABLE calls ADD COLUMN cls TEXT DEFAULT ''")     # added later: licence class of the caller
        if self._meta("salt") is None:
            self._set_meta("salt", secrets.token_hex(16))
        self.salt = self._meta("salt")

    def _meta(self, key: str) -> Optional[str]:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    # ---- devices ------------------------------------------------------------------------
    def register(self, call: str, now: float) -> str:
        """Registers one device for a call sign and returns its token. Only the hash is stored."""
        if self.db.execute("SELECT COUNT(*) FROM devices").fetchone()[0] >= MAX_DEVICES:
            raise LimitReached("no more registrations possible at the moment")
        if self.db.execute("SELECT COUNT(*) FROM devices WHERE call=?", (call,)).fetchone()[0] >= MAX_DEVICES_PER_CALL:
            raise LimitReached("too many devices for this call sign")
        token = secrets.token_urlsafe(32)
        self.db.execute("INSERT INTO devices VALUES (?,?,?,?)", (_hash(token), call, now, now))
        return token

    def unregister(self, token: str) -> bool:
        self.db.execute("DELETE FROM push WHERE device=?", (_hash(token),))
        removed = self.db.execute("DELETE FROM devices WHERE token=?", (_hash(token),)).rowcount > 0
        self.db.execute("DELETE FROM names WHERE call NOT IN (SELECT call FROM devices)")
        return removed

    def remove_call(self, call: str) -> bool:
        """Deletes everything kept for a call sign: its devices, their push addresses, its name and the
        calls waiting for it. True if it was registered."""
        self.db.execute("DELETE FROM push WHERE device IN (SELECT token FROM devices WHERE call=?)", (call,))
        removed = self.db.execute("DELETE FROM devices WHERE call=?", (call,)).rowcount > 0
        self.db.execute("DELETE FROM names WHERE call=?", (call,))
        self.db.execute("DELETE FROM calls WHERE target=?", (call,))
        return removed

    def device_id(self, token: str) -> str:
        """What the hub keeps of a token: its hash. Names a device without knowing the token."""
        return _hash(token)

    # ---- push for iPhones ---------------------------------------------------------------
    def set_push(self, token: str, apns: str, sandbox: bool) -> bool:
        """Keeps the address Apple issued for an iPhone, or forgets it if apns is empty.
        False if the token is not registered."""
        device = _hash(token)
        if not self.db.execute("SELECT 1 FROM devices WHERE token=?", (device,)).fetchone():
            return False
        if apns:
            self.db.execute("INSERT INTO push VALUES (?,?,?) ON CONFLICT(device) DO UPDATE SET apns=excluded.apns, sandbox=excluded.sandbox",
                            (device, apns, int(sandbox)))
        else:
            self.db.execute("DELETE FROM push WHERE device=?", (device,))
        return True

    def push_targets(self, call: str) -> list[tuple[str, str, bool]]:
        """The iPhones registered for a call sign: device id, address at Apple, sandbox."""
        rows = self.db.execute("SELECT p.device, p.apns, p.sandbox FROM push p JOIN devices d ON d.token=p.device WHERE d.call=?", (call,))
        return [(r[0], r[1], bool(r[2])) for r in rows]

    def drop_push(self, apns: str) -> None:
        """Apple says the address is no longer valid."""
        self.db.execute("DELETE FROM push WHERE apns=?", (apns,))

    def device(self, token: str, now: float) -> Optional[str]:
        """The call sign a token belongs to, or None."""
        row = self.db.execute("SELECT call FROM devices WHERE token=?", (_hash(token),)).fetchone()
        if row:
            self.db.execute("UPDATE devices SET seen=? WHERE token=?", (now, _hash(token)))
        return row[0] if row else None

    def set_name(self, call: str, name: str) -> None:
        """The name the station gave for a registered call sign; the hub has no register to look it up in."""
        self.db.execute("INSERT INTO names VALUES (?,?) ON CONFLICT(call) DO UPDATE SET name=excluded.name", (call, name))

    def name(self, call: str) -> str:
        row = self.db.execute("SELECT name FROM names WHERE call=?", (call,)).fetchone()
        return row[0] if row else ""

    def last_seen(self) -> dict[str, float]:
        """For every registered call sign when one of its apps was last connected."""
        return {call: seen for call, seen in self.db.execute("SELECT call, MAX(seen) FROM devices GROUP BY call") if seen}

    def touch(self, device: str, now: float) -> None:
        """An app of this device (its id, the hash of the token) was connected until now."""
        self.db.execute("UPDATE devices SET seen=? WHERE token=?", (now, device))

    def subscribers(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT DISTINCT call FROM devices ORDER BY call")]

    # ---- calls and numbers ----------------------------------------------------------------
    def add_call(self, ts: float, target: str, source: str, source_name: str, conf: float = 0.0, cls: str = "") -> None:
        self.db.execute("INSERT INTO calls (ts,target,source,source_name,conf,cls) VALUES (?,?,?,?,?,?)", (ts, target, source, source_name, conf, cls))
        self._set_meta("calls", str(self.count_calls() + 1))

    def calls_for(self, call: str, limit: int = 30) -> list[dict]:
        rows = self.db.execute("SELECT ts,target,source,source_name,conf,cls FROM calls WHERE target=? ORDER BY ts DESC LIMIT ?", (call, limit))
        return [dict(zip(("ts", "target", "source", "source_name", "conf", "cls"), r)) for r in rows]

    def count_calls(self) -> int:
        return int(self._meta("calls") or 0)

    def add_heard(self, call: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO heard VALUES (?)", (_hash(self.salt + call),))

    def stats(self) -> dict:
        return {
            "registered": self.db.execute("SELECT COUNT(DISTINCT call) FROM devices").fetchone()[0],
            "heard": self.db.execute("SELECT COUNT(*) FROM heard").fetchone()[0],
            "calls": self.count_calls(),
        }

    def prune(self, now: float) -> None:
        self.db.execute("DELETE FROM devices WHERE seen<?", (now - DEVICE_IDLE_DAYS * 86400,))
        self.db.execute("DELETE FROM calls WHERE ts<?", (now - CALL_KEEP_HOURS * 3600,))
        self.db.execute("DELETE FROM push WHERE device NOT IN (SELECT token FROM devices)")
        self.db.execute("DELETE FROM names WHERE call NOT IN (SELECT call FROM devices)")
