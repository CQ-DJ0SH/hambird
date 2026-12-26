"""HamBird hub: the public side of HamBird, meant for svr.hambird.de behind a TLS proxy.

  - The station (the HamBird server next to the radio) connects from inside its network to
    /ws/station and reports its state, the stations heard and the calls. Nothing has to be
    opened at the station.
  - The app registers a call sign (POST /api/register), keeps /ws/app open and is told
    about calls for it.
  - GET /api/status gives the website the state and three numbers. No call signs.
  - An iPhone cannot keep /ws/app open in the background. It may hand in the address Apple
    issued for it (POST /api/push); the hub then asks Apple to notify it of a call while its
    app is not connected. See push.py for what is sent and for the settings.

Settings (environment):
  HAMBIRD_HUB_DB            path of the SQLite file (default: ./hub.db)
  HAMBIRD_HUB_STATION_KEY   secret the station presents; without it no station can connect
  HAMBIRD_HUB_ORIGINS       websites allowed to read /api/status from a browser
                            (default: https://hambird.de,https://www.hambird.de)
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import demo, push
from .store import LimitReached, Store, is_call

log = logging.getLogger("hambird.hub")
STATION_KEY = os.environ.get("HAMBIRD_HUB_STATION_KEY", "")
ORIGINS = [o for o in os.environ.get("HAMBIRD_HUB_ORIGINS", "https://hambird.de,https://www.hambird.de").split(",") if o]

REGISTER_PER_HOUR = 10        # registrations per address
NAMES_PER_HOUR = 60           # names a registered call sign may ask for, for the lists of its app
APP_SOCKETS_PER_IP = 20
APP_SOCKETS_MAX = 3000
KEEPALIVE_S = 25
LOOKUP_S = 5                # how long the station has to answer a question about a call sign
HEARD_MAX = 16
FREQUENCY_RE = re.compile(r"^\d{2,4}\.\d{1,4}$")

store: Store = None  # type: ignore[assignment]


class Station:
    """The one station and what it reported last. Kept in memory only."""

    def __init__(self) -> None:
        self.ws: Optional[WebSocket] = None
        self.since = 0.0
        self.source_connected = False
        self.asr = False
        self.repeater = ""        # call sign of the repeater the station listens on
        self.frequency = ""       # its frequency in MHz, as text
        self.heard: list[dict] = []
        self.lookups: dict[int, asyncio.Future] = {}      # questions to the station that wait for an answer
        self.asked = 0

    async def lookup(self, call: str) -> Optional[dict]:
        """Asks the station whether a call sign is in the register. The hub keeps no register: the
        answer, with the name to show, comes from the station. None: no station, or no answer in time."""
        if self.ws is None:
            return None
        self.asked += 1
        number, answer = self.asked, asyncio.get_running_loop().create_future()
        self.lookups[number] = answer
        try:
            await self.ws.send_json({"t": "lookup", "id": number, "call": call})
            return await asyncio.wait_for(answer, timeout=LOOKUP_S)
        except Exception:  # noqa: BLE001 - link gone or no answer
            return None
        finally:
            self.lookups.pop(number, None)

    @property
    def online(self) -> bool:
        return self.ws is not None

    @property
    def listening(self) -> bool:
        return self.online and self.source_connected and self.asr

    def status(self) -> dict:
        return {"online": self.online, "listening": self.listening, "repeater": self.repeater if self.online else "",
                "frequency": self.frequency if self.online else ""}


station = Station()
apps: dict[str, set[asyncio.Queue]] = defaultdict(set)      # call sign -> queues of its connected apps
connected: dict[str, int] = defaultdict(int)                # device id -> open connections of that device
sockets_per_ip: dict[str, int] = defaultdict(int)
register_log: dict[str, deque] = defaultdict(deque)


def to_apps(msg: dict, call: Optional[str] = None) -> None:
    """Queues a message for the apps of one call sign, or for all apps."""
    for queues in ([apps.get(call, set())] if call else list(apps.values())):
        for q in list(queues):
            if q.full():
                q.get_nowait()
            q.put_nowait(msg)


async def to_station(msg: dict) -> None:
    if station.ws is not None:
        try:
            await station.ws.send_json(msg)
        except Exception:  # noqa: BLE001 - the receive loop notices the lost link
            pass


def presence() -> dict:
    """For every registered call sign whether its app can be reached now: "online" with an open
    connection, "push" if only Apple can wake it, else "offline". For the dashboard of the station."""
    wakes = push.enabled()
    return {c: "online" if apps.get(c) else "push" if wakes and store.push_targets(c) else "offline"
            for c in store.subscribers()}


def tell_presence() -> None:
    # seen: when an app of the call sign was last connected, for the dashboard
    asyncio.get_running_loop().create_task(to_station({"t": "presence", "apps": presence(), "seen": store.last_seen()}))


async def housekeeping() -> None:
    while True:
        store.prune(time.time())
        for ip in [ip for ip, log_ in register_log.items() if not log_ or log_[-1] < time.time() - 3600]:
            del register_log[ip]
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global store
    store = Store(os.environ.get("HAMBIRD_HUB_DB", "hub.db"))
    task = asyncio.create_task(housekeeping())
    yield
    task.cancel()


app = FastAPI(title="HamBird hub", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET"])


def client_ip(scope_client) -> str:
    return scope_client.host if scope_client else "?"


@app.get("/")
async def root() -> RedirectResponse:
    """Nothing to see at the root: people who end up here are sent to the website."""
    return RedirectResponse("https://hambird.de/", status_code=302)


# ---- public status ----------------------------------------------------------------------------
@app.get("/api/status")
async def status() -> JSONResponse:
    body = {"now": time.time(), **station.status(), "since": station.since if station.online else 0, **store.stats()}
    return JSONResponse(body, headers={"Cache-Control": "no-store"})


# ---- registration -----------------------------------------------------------------------------
class Register(BaseModel):
    call: str = Field(max_length=16)


class Token(BaseModel):
    token: str = Field(max_length=100)


@app.post("/api/register", status_code=201)
async def register(req: Register, request: Request) -> dict:
    call = req.call.upper().strip()
    if not is_call(call):
        raise HTTPException(400, "not a call sign")
    now, recent = time.time(), register_log[client_ip(request.client)]
    while recent and recent[0] < now - 3600:
        recent.popleft()
    if len(recent) >= REGISTER_PER_HOUR:
        raise HTTPException(429, "too many registrations, try again later")
    recent.append(now)
    if demo.is_review(call):                 # the call sign for a review of the app: made-up data only
        return {"call": call, "name": demo.NAME, "token": demo.token(store.salt), **demo.STATUS}
    found = await station.lookup(call)       # only the station has the register
    if not found or not isinstance(found.get("known"), bool):
        raise HTTPException(503, "the register of call signs is not available")
    if not found["known"]:
        raise HTTPException(403, "this call sign is not in the register")
    name = sent_name(found.get("name"))
    try:
        token = store.register(call, now)
        store.set_name(call, name)
    except LimitReached as e:
        raise HTTPException(409, str(e))
    await to_station({"t": "subscribers", "calls": store.subscribers()})
    tell_presence()
    return {"call": call, "name": name, "token": token, **station.status()}


@app.post("/api/unregister")
async def unregister(req: Token) -> dict:
    if demo.is_token(req.token, store.salt):
        return {"removed": True}             # nothing was stored for it
    removed = store.unregister(req.token)
    if removed:
        await to_station({"t": "subscribers", "calls": store.subscribers()})
        tell_presence()
    return {"removed": removed}


class NameOf(BaseModel):
    token: str = Field(max_length=100)
    call: str = Field(max_length=16)


name_log: dict[str, deque] = defaultdict(deque)       # call sign of the asking app -> times of its questions


@app.post("/api/name")
async def name_of(req: NameOf) -> dict:
    """A registered app asks for the name that goes with a call sign, for the lists the user keeps on the
    phone. The answer comes from the station, as for a registration, and is not stored here; the name is the
    one the station also sends with the stations heard."""
    now = time.time()
    if demo.is_token(req.token, store.salt):     # the review call sign learns nothing from the register
        return demo.name_of(req.call.upper().strip())
    owner = store.device(req.token, now)
    if not owner:
        raise HTTPException(404, "not registered")
    call = req.call.upper().strip()
    if not is_call(call):
        raise HTTPException(400, "not a call sign")
    recent = name_log[owner]
    while recent and recent[0] < now - 3600:
        recent.popleft()
    if len(recent) >= NAMES_PER_HOUR:
        raise HTTPException(429, "too many questions, try again later")
    recent.append(now)
    found = await station.lookup(call)
    if not found or not isinstance(found.get("known"), bool):
        raise HTTPException(503, "the register of call signs is not available")
    return {"call": call, "known": found["known"], "name": sent_name(found.get("name")) if found["known"] else ""}


# ---- push for iPhones ---------------------------------------------------------------------------
class Push(BaseModel):
    token: str = Field(max_length=100)
    apns: str = Field(max_length=200, pattern=r"^([0-9a-f]{64,200})?$")     # empty: no push any more
    sandbox: bool = False


@app.post("/api/push")
async def set_push(req: Push) -> dict:
    """An iPhone hands in the address Apple issued for it, or takes it back. The answer says
    whether this hub sends push at all."""
    if demo.is_token(req.token, store.salt):
        return {"push": False}               # no calls for it, so nothing to wake it for
    if not store.set_push(req.token, req.apns, req.sandbox):
        raise HTTPException(404, "not registered")
    tell_presence()
    return {"push": push.enabled()}


async def push_call(target: str, test: bool) -> None:
    """Notifies the iPhones of a call sign through Apple, except those whose app is connected
    right now: they have the call already."""
    for device, apns, sandbox in store.push_targets(target):
        if connected.get(device):
            continue
        if await push.send(apns, sandbox, test) is False:
            store.drop_push(apns)


# ---- the app ----------------------------------------------------------------------------------
@app.websocket("/ws/app")
async def ws_app(ws: WebSocket) -> None:
    ip = client_ip(ws.client)
    if sockets_per_ip[ip] >= APP_SOCKETS_PER_IP or sum(sockets_per_ip.values()) >= APP_SOCKETS_MAX:
        await ws.close(code=1013)
        return
    await ws.accept()
    sockets_per_ip[ip] += 1
    q: asyncio.Queue = asyncio.Queue(maxsize=16)
    call = device = None
    try:
        # The token comes in the first message, not in the address, so it stays out of proxy logs
        first = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
        if demo.is_token(str(first.get("token", ""))[:100], store.salt):
            # the review call sign: made-up lists, and it is not among the apps, so nothing real reaches it
            await ws.send_json(demo.hello(time.time()))
            gone = asyncio.create_task(ws.receive())
            while not (await asyncio.wait({gone}, timeout=KEEPALIVE_S))[0]:
                await ws.send_json({"t": "status", **demo.STATUS})
            return
        call = store.device(str(first.get("token", ""))[:100], time.time())
        if not call:
            await ws.send_json({"t": "unknown"})      # registration gone: the app registers again
            await ws.close(code=4401)
            return
        apps[call].add(q)
        tell_presence()
        device = store.device_id(str(first.get("token", ""))[:100])
        connected[device] += 1
        await ws.send_json({"t": "hello", "call": call, "name": store.name(call), **station.status(),
                            "calls": store.calls_for(call), "heard": station.heard})
        # the app sends nothing more; reading notices at once when it goes away, so that the station's
        # dashboard does not show it as connected until the next keep-alive
        gone = asyncio.create_task(ws.receive())
        while True:
            try:
                waiting = asyncio.create_task(q.get())
                await asyncio.wait({waiting, gone}, timeout=KEEPALIVE_S, return_when=asyncio.FIRST_COMPLETED)
                if gone.done():
                    waiting.cancel()
                    return
                if not waiting.done():
                    waiting.cancel()
                    raise asyncio.TimeoutError
                msg = waiting.result()
                await ws.send_json(msg)
                if msg.get("t") == "unknown":     # the registration was deleted meanwhile
                    await ws.close(code=4401)
                    return
            except asyncio.TimeoutError:
                await ws.send_json({"t": "status", **station.status()})
    except (WebSocketDisconnect, RuntimeError, asyncio.TimeoutError, ValueError, AttributeError):
        pass
    finally:
        if "gone" in locals():
            gone.cancel()
        sockets_per_ip[ip] -= 1
        if sockets_per_ip[ip] <= 0:
            del sockets_per_ip[ip]
        if device:
            store.touch(device, time.time())      # connected until now
            connected[device] -= 1
            if connected[device] <= 0:
                del connected[device]
        if call:
            apps[call].discard(q)
            if not apps[call]:
                del apps[call]
            tell_presence()


# ---- the station ------------------------------------------------------------------------------
def conf(value) -> float:
    """Confidence of a recognition as the station reports it, kept between 0 and 1."""
    try:
        return round(min(1.0, max(0.0, float(value or 0))), 2)
    except (TypeError, ValueError):
        return 0.0


def sent_name(value) -> str:
    """A name as the station sends it: plain printable text of limited length, or nothing."""
    name = " ".join(str(value).split()) if isinstance(value, str) else ""
    return name[:60] if name.isprintable() else ""


def station_message(m: dict) -> None:
    t = m.get("t")
    if t == "status":
        station.source_connected = bool(m.get("connected"))
        station.asr = bool(m.get("asr_enabled")) and bool(m.get("asr_ready"))
        repeater = str(m.get("repeater") or "").upper()
        station.repeater = repeater if is_call(repeater) else ""
        frequency = str(m.get("frequency") or "")
        station.frequency = frequency if FREQUENCY_RE.match(frequency) else ""
        to_apps({"t": "status", **station.status()})
    elif t == "lookup":                   # the answer to a question of register()
        waiting = station.lookups.get(m.get("id"))
        if waiting and not waiting.done():
            waiting.set_result(m)
    elif t == "unregister":               # the operator deleted a registration in the dashboard
        gone = str(m.get("call", "")).upper()
        if store.remove_call(gone):
            to_apps({"t": "unknown"}, gone)       # its apps are told and disconnected
            log.info("a registration was deleted by the station")
        asyncio.get_running_loop().create_task(to_station({"t": "subscribers", "calls": store.subscribers()}))
        tell_presence()
    elif t == "names":                    # the names of the registered call signs, as the apps may show them
        given = m.get("names") if isinstance(m.get("names"), dict) else {}
        for c in store.subscribers():
            if c in given:
                store.set_name(c, sent_name(given[c]))
    elif t == "heard":
        heard = []
        for h in list(m.get("list") or [])[:HEARD_MAX]:
            c = str(h.get("call", "")).upper()
            if is_call(c) or (3 <= len(c) <= 9 and c.replace("/", "").isalnum()):
                cls = str(h.get("cls") or "")       # licence class from the register, as the station knows it
                heard.append({"call": c, "last": float(h.get("last") or 0), "conf": conf(h.get("conf")),
                              "cls": cls if cls in ("A", "E", "N") else "", "name": sent_name(h.get("name"))})
                store.add_heard(c)
        station.heard = heard
        to_apps({"t": "heard", "heard": heard})
    elif t == "call":
        # the caller's name is what the station sends: the first name, or the whole name if its operator
        # switched that on in the dashboard
        target, source = str(m.get("target", "")).upper(), str(m.get("source", "")).upper()
        if not is_call(target) or not (3 <= len(source) <= 9):
            return
        call = {"ts": float(m.get("ts") or time.time()), "target": target, "source": source,
                "source_name": "Dashboard" if m.get("test") is True else sent_name(m.get("source_name")), "conf": conf(m.get("conf")),
                "cls": m.get("cls") if m.get("cls") in ("A", "E", "N") else ""}      # the caller's licence class
        if m.get("test") is True:         # a test from the dashboard: delivered, but neither kept nor counted
            to_apps({"t": "call", **call, "test": True}, target)
            asyncio.get_running_loop().create_task(push_call(target, True))
            return
        store.add_call(**call)
        to_apps({"t": "call", **call}, target)
        asyncio.get_running_loop().create_task(push_call(target, False))


@app.websocket("/ws/station")
async def ws_station(ws: WebSocket) -> None:
    given = ws.headers.get("authorization", "")
    if not STATION_KEY or not hmac.compare_digest(given.encode(), ("Bearer " + STATION_KEY).encode()):
        await ws.close(code=4401)
        return
    await ws.accept()
    if station.ws is not None:            # a new link replaces a stale one
        try:
            await station.ws.close(code=4000)
        except Exception:  # noqa: BLE001
            pass
    station.ws, station.since = ws, time.time()
    station.source_connected = station.asr = False
    log.info("station connected")
    try:
        await ws.send_json({"t": "subscribers", "calls": store.subscribers()})
        await ws.send_json({"t": "presence", "apps": presence(), "seen": store.last_seen()})
        while True:
            try:
                station_message(json.loads(await ws.receive_text()))
            except (ValueError, TypeError, AttributeError):
                continue                   # a malformed message is skipped, the link stays
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if station.ws is ws:
            station.ws, station.heard = None, []
            to_apps({"t": "status", **station.status()})
            log.info("station gone")
