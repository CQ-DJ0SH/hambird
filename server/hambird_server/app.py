"""HamBird server: follows the call sign recognition of tmv71-remote, infers calls and the list
of stations heard, and shows both on a dashboard. Separate from tmv71-remote; it only reads its
WebSocket /ws/callsign and, for the frequency of the radio, its GET /api/status.

Settings (environment):
  HAMBIRD_TMV71_WS   wss://127.0.0.1:8443/ws/callsign?client=hambird
  HAMBIRD_SOURCE     tmv71 (default) or audio: recognise the call signs here, from a sound input, without
                     tmv71-remote (see listen.py). The source, the device and the frequency can be changed
                     in the dashboard; these give the values to start with. For audio:
  HAMBIRD_AUDIO_DEVICE   ALSA device to record from (default: default)
  HAMBIRD_AUDIO_CMD      the command that delivers 16 kHz mono 16-bit samples, instead of arecord on that device
  HAMBIRD_AUDIO_SQUELCH  level in dB below which nothing is fed to the recognition (default -45, "off": always)
  HAMBIRD_VOSK_MODEL     directory of the speech model (default: models/<the model of the region>)
  HAMBIRD_ASR_REGION     de (default) or us: spelling words and shape of the call signs
  HAMBIRD_FREQUENCY      frequency the receiver is on in MHz, e.g. 439.425, to name the repeater
  HAMBIRD_CALLSIGNS  register of call signs as tmv71-remote caches it (tab separated: call, class, name, ...),
                     read for the names of the subscribers (default: /opt/tmv71-remote/models/rufzeichenliste.txt)
  HAMBIRD_DATA       directory for subscribers.json, settings.json, calls.jsonl and recognitions.jsonl
                     (default: ./data)
  HAMBIRD_SENDER     sender ID in the frames, 0 to 15 (default 1), until the LoRa settings name one
  HAMBIRD_LORA_FAKE  1: no radio chip, the LoRa transmitter only pretends to send (to look at the dashboard)
  HAMBIRD_SIMULATE   1 allows POST /api/simulate (feeding test recognitions)
  HAMBIRD_HUB_WS     wss://svr.hambird.de/ws/station: reports to the public hub, optional
  HAMBIRD_HUB_KEY    the station key of that hub
LAN only: there is no authentication, like tmv71-remote.
"""
from __future__ import annotations

import asyncio
import json
import re
import logging
import os
import secrets
import ssl
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

import websockets
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import SOURCE, __version__, protocol, system
from . import register as register_list
from .channel import Channel
from .history import KEEP_DAYS, KEEP_MAX, RANGES, History
from .logic import Call, Recognition, State, app_conf, from_message
from . import lora as lora_radio
from . import remote
from .spelling import correct
from .uplink import Uplink

log = logging.getLogger("hambird")
# The two links of this server. The environment gives the values to start with; what is saved in
# the dashboard (connection.json in HAMBIRD_DATA) goes before it.
conn = {"tmv71_ws": os.environ.get("HAMBIRD_TMV71_WS", "wss://127.0.0.1:8443/ws/callsign?client=hambird"),
        "hub_ws": os.environ.get("HAMBIRD_HUB_WS", ""), "hub_key": os.environ.get("HAMBIRD_HUB_KEY", ""),
        "source": "audio" if os.environ.get("HAMBIRD_SOURCE", "tmv71").lower() == "audio" else "tmv71",
        "audio_device": os.environ.get("HAMBIRD_AUDIO_DEVICE", "default"),
        "frequency": os.environ.get("HAMBIRD_FREQUENCY", "").strip().replace(",", "."),
        # the country of the call signs: its register, and with the sound input its spelling words and model
        "region": register_list.region_of(os.environ.get("HAMBIRD_ASR_REGION", "de"))}


def vosk_model() -> str:
    """The speech model: the one named in the environment while the region is the one it was installed for,
    else the region's model next to it."""
    from .spelling import region as spelling_region
    name, given = spelling_region(conn["region"]).model, os.environ.get("HAMBIRD_VOSK_MODEL", "")
    if given and conn["region"] == register_list.region_of(os.environ.get("HAMBIRD_ASR_REGION", "de")):
        return given
    return str(Path(given).parent / name) if given else "models/" + name
DEVICE_RE = re.compile(r"^[A-Za-z0-9_:,.=-]{1,80}$")


def audio() -> bool:
    """Whether the server recognises the call signs itself, from a sound input."""
    return conn["source"] == "audio"


def audio_ready() -> bool:
    """Whether the stand-alone recognition is installed: the package and the speech model."""
    import importlib.util
    return importlib.util.find_spec("vosk") is not None and Path(vosk_model()).is_dir()
WS_URL_RE = re.compile(r"^wss?://[A-Za-z0-9.\-\[\]:]+(/[\x21-\x7e]*)?$")
DATA = Path(os.environ.get("HAMBIRD_DATA", "data"))
SIMULATE = os.environ.get("HAMBIRD_SIMULATE", "0") == "1"
STATIC = Path(__file__).resolve().parent.parent / "static"

state = State(sender=int(os.environ.get("HAMBIRD_SENDER", "1")) & 0x0F)
source = {"url": conn["tmv71_ws"], "connected": False, "since": 0.0, "asr_enabled": None, "asr_ready": None,
          "last_event": 0.0, "error": "", "overs": False}
started = time.time()
local_subscribers: set[str] = set()     # entered in the dashboard, kept on disk
hub_subscribers: set[str] = set()       # registered through the app, sent by the hub
REGISTER = os.environ.get("HAMBIRD_CALLSIGNS", "")
classes: dict[str, str] = {}            # call sign -> licence class (A, E or N), from the register
names: dict[str, str] = {}              # call sign -> holder, from the register; see shown_name() for what leaves this machine
names_mtime = None                       # (path, time) of the register that was read
# full_names: whether the whole name from the register goes to the hub and so to the apps; off, only the
# first name goes and the rest stays on this machine. The hub has no register of its own.
settings: dict = {"full_names": False, "keep_days": KEEP_DAYS, "relays": {}}         # table from the dashboard: frequency in MHz (text) -> call sign of the repeater
radio = {"frequency": ""}               # frequency the radio receives on, read from tmv71-remote
FREQUENCY_RE = re.compile(r"^\d{2,4}\.\d{3,4}$")


def mhz(hz: int) -> str:
    """439425000 -> "439.425", 439412500 -> "439.4125": the form used as key of the table."""
    text = f"{hz / 1e6:.4f}"
    return text[:-1] if text.endswith("0") else text


def repeater() -> str:
    """The repeater on the frequency the radio is on, as the table names it; empty if it does not."""
    return settings["relays"].get(radio["frequency"], "")


def apply_subscribers() -> None:
    state.subscribers = local_subscribers | hub_subscribers


def heard_over(calls: list) -> None:
    """The stand-alone recognition heard an utterance: its call signs, in the order spoken. With a register
    only the call signs in it count; the others are shown in the list of recognitions as not valid."""
    load_names()
    now = time.time()
    source["last_event"] = now
    for i, (call, conf) in enumerate(calls):
        call = correct(call, names)
        take(Recognition(now + i / 1000, call, conf, not names or call in names, names.get(call, ""), ""))


def register_file() -> Path:
    """The register of the region in use: the one this server loaded itself, else the file named in the
    environment, else the cache of tmv71-remote."""
    name = register_list.SOURCES[conn["region"]][1]
    own = DATA / name
    return own if own.exists() else given_register()


def given_register() -> Path:
    if REGISTER and conn["region"] == register_list.region_of(os.environ.get("HAMBIRD_ASR_REGION", "de")):
        return Path(REGISTER)
    return Path("/opt/tmv71-remote/models") / register_list.SOURCES[conn["region"]][1]


loading = {"busy": False, "error": ""}       # the register being fetched and read, see load_register


def register_status() -> dict:
    path = register_file()
    try:
        date = path.stat().st_mtime
    except OSError:
        date = 0
    return {"count": len(names), "date": date, "own": path != given_register(), "region": conn["region"], **loading}


async def load_register() -> None:
    """Fetches the register of the region (Bundesnetzagentur or FCC) and reads it, in a process of its own:
    it takes minutes and memory, and neither should be the server's."""
    loading.update(busy=True, error="")
    publish()
    region = conn["region"]
    url, name = register_list.SOURCES[region][:2]
    if region == "de":
        url = os.environ.get("HAMBIRD_REGISTER_URL", url)
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "hambird_server.register", url, str(DATA / name), region, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await asyncio.wait_for(proc.communicate(), 1800)
        if proc.returncode:
            raise RuntimeError((err.decode(errors="replace").strip().splitlines() or ["failed"])[-1])
        log.info("register loaded: %s call signs", out.decode().strip())
    except Exception as e:  # noqa: BLE001 - shown in the dashboard
        loading["error"] = str(e)[:200]
        log.warning("register: %s", loading["error"])
    loading["busy"] = False
    load_names()
    publish()


def load_names() -> None:
    """Reads the names from the register, again when the file changes. Without the file there are no names."""
    global names_mtime
    path = register_file()
    try:
        mtime = (str(path), path.stat().st_mtime)
        if mtime == names_mtime:
            return
        found, found_classes = {}, {}
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                # tmv71-remote's cache has call sign, class, name; a plain list has call sign, name
                name = cols[2] if len(cols) >= 3 else cols[1] if len(cols) == 2 else ""
                if name.strip():
                    found[cols[0].strip().upper()] = name.strip()
                # Germany: A, E, N. United States: T, G, A, E and the older N and P
                if len(cols) >= 3 and cols[1].strip() in ("A", "E", "N", "T", "G", "P"):
                    found_classes[cols[0].strip().upper()] = cols[1].strip()
        names.clear()
        names.update(found)
        classes.clear()
        classes.update(found_classes)
        names_mtime = mtime
        log.info("register: %d names", len(names))
    except OSError:
        if names_mtime and names_mtime[0] != str(path):      # another region, and its register is not there
            names.clear()
            classes.clear()
            names_mtime = None


def from_hub(calls) -> None:
    """The hub sent its list. None means the link dropped: the last list stays in use."""
    if calls is not None:
        hub_subscribers.clear()
        hub_subscribers.update(c for c in calls if protocol.is_call(c))
        load_names()
        apply_subscribers()
    publish()


uplink = Uplink(conn["hub_ws"], conn["hub_key"], from_hub, lambda call: lookup(call))
uplink.on_presence = lambda: publish()
history = History()                     # recognitions and calls for the timeline, kept on disk
channel = Channel()                     # carrier and audio level over time, for the timeline
POLL_S = 2                              # how often tmv71-remote is asked for carrier and level
CHANNEL_SAVE_S = 300
clients: set[asyncio.Queue] = set()
loop_ref: dict = {}                     # the event loop, for the radio thread


def lora_changed() -> None:
    """Called from the radio thread when a frame went out or came in: tell the dashboards."""
    loop = loop_ref.get("loop")
    if loop and not loop.is_closed():
        loop.call_soon_threadsafe(publish_local)


lora = lora_radio.Lora(lora_changed, lora_radio.Fake if os.environ.get("HAMBIRD_LORA_FAKE") == "1" else lora_radio.SX1262)


# ---- The transmitter unit (module "remote") ------------------------------------------------
unit_link: dict = {"queue": None}       # what waits to be sent to the unit connected; None: no unit


def unit_send(msg: dict | None) -> None:
    """Hands a message to the unit, from the event loop or from a thread; None closes its connection.
    Without a unit, or with a queue that is full, it is dropped: the unit gets everything anew when it connects."""
    def put() -> None:
        q = unit_link["queue"]
        if q is not None and not q.full():
            q.put_nowait(msg)
    loop = loop_ref.get("loop")
    if loop and not loop.is_closed():
        loop.call_soon_threadsafe(put)


def unit_key() -> bytes | None:
    """The key shared with the unit, from HAMBIRD_DATA/transmitter.key; None if there is none."""
    try:
        text = (DATA / "transmitter.key").read_text().strip()
    except OSError:
        return None
    return bytes.fromhex(text) if remote.KEY_RE.match(text) else None


lora.forward = unit_send
UNIT_PORT = 8461
unit_state = {"error": "", "wake": None}      # why there is no connection to the unit, and what ends the wait for the next try


def unit_url() -> str | None:
    """Where the unit is to be found, as the dashboard names it; None if it is not to be connected."""
    address = lora.settings.get("unit_address", "")
    if lora.settings["module"] != "remote" or not address:
        return None
    host, _, port = address.partition(":")
    return f"ws://{host}:{port or UNIT_PORT}/"


def unit_retry() -> None:
    """Settings or key changed: the connection to the unit is made anew, at once."""
    def now() -> None:
        unit_send(None)
        if unit_state["wake"]:
            unit_state["wake"].set()
    loop = loop_ref.get("loop")
    if loop and not loop.is_closed():
        loop.call_soon_threadsafe(now)


async def unit_session(ws, key: bytes) -> None:
    """One connection to the unit (docs/transmitter-api.md). Each side names a random value first; everything
    after that is sealed with the key and both values, so neither side can be played an old conversation."""
    theirs = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
    if not isinstance(theirs, dict) or theirs.get("t") != "challenge" or not re.fullmatch(r"[0-9a-f]{16,64}", str(theirs.get("nonce"))):
        raise ValueError("no challenge")
    mine = secrets.token_hex(16)
    await ws.send(json.dumps({"t": "challenge", "nonce": mine}))
    link = remote.Link(key, theirs["nonce"] + mine)
    hello = link.read(await asyncio.wait_for(ws.recv(), timeout=10))
    if hello["t"] != "hello":
        raise ValueError("no hello")
    q: asyncio.Queue = asyncio.Queue(maxsize=32)
    unit_link["queue"] = q
    unit_state["error"] = ""
    lora.unit_hello(hello)
    log.info("transmitter unit connected: %s, %s, firmware %s", lora.unit["id"], lora.unit["board"], lora.unit["firmware"])
    publish_local()

    async def outgoing() -> None:
        while True:
            msg = await q.get()
            if msg is None:
                await ws.close()
                return
            await ws.send(link.write(msg))

    task = asyncio.create_task(outgoing())
    try:
        while True:
            msg = link.read(await asyncio.wait_for(ws.recv(), timeout=45))
            if msg["t"] == "status":
                lora.unit_status(msg)
                unit_send({"t": "ack"})               # the unit takes silence for a lost server
            elif msg["t"] == "frame":
                lora.unit_frame(msg)
            elif msg["t"] == "ota":
                lora.unit_ota(msg)
                log.info("transmitter unit: firmware update %s %s", lora.unit["ota"]["state"], lora.unit["ota"]["detail"])
            elif msg["t"] == "ota_get":
                piece = remote.firmware_chunk(UNIT_FIRMWARE, msg)
                if piece:
                    unit_send(piece)
                continue
            publish_local()
    finally:
        task.cancel()
        unit_link["queue"] = None
        lora.unit_gone()
        publish_local()


async def unit_client() -> None:
    """Keeps the connection to the transmitter unit: the server calls the unit at the address set in the
    dashboard, and tries again every ten seconds while it does not answer."""
    unit_state["wake"] = asyncio.Event()
    while True:
        unit_state["wake"].clear()
        url, key = unit_url(), unit_key()
        if url and key:
            try:
                async with websockets.connect(url, open_timeout=8, ping_interval=None, max_size=8192) as ws:
                    await unit_session(ws, key)
                error = "connection closed"
            except ValueError as e:                    # not the unit, or not our key
                error = str(e) or "not accepted"
            except (asyncio.TimeoutError, TimeoutError):
                error = "no answer"
            except (OSError, websockets.WebSocketException) as e:
                error = "not reachable" if isinstance(e, OSError) else "connection closed"
            if unit_state["error"] != error:
                log.info("transmitter unit at %s: %s", url, error)
            unit_state["error"] = error
            publish_local()
        else:
            unit_state["error"] = ""
        try:
            await asyncio.wait_for(unit_state["wake"].wait(), timeout=10 if url and key else 3600)
        except asyncio.TimeoutError:
            pass
# The unit's firmware this server can hand out: next to the server where it is installed, else as built in the repository
_HERE = Path(__file__).resolve().parent.parent
UNIT_FIRMWARE = Path(os.environ.get("HAMBIRD_UNIT_FIRMWARE") or
                     (_HERE / "unit-firmware" if (_HERE / "unit-firmware").is_dir() else _HERE.parent / "transmitter" / "build"))


def unit_firmware() -> dict:
    """Version and number of files of the firmware on offer, for the dashboard; empty if there is none."""
    found = remote.firmware(UNIT_FIRMWARE, (lora.unit or {}).get("image", ""))
    return {"version": found["version"], "files": len(found["files"])} if found else {}


def apply_lora(values: dict) -> None:
    """Starts the transmitter with these settings; the sender ID in the frames shown is the one it uses."""
    lora.configure(values)
    state.sender = lora.settings["sender"]
    unit_retry()


# ---- Persistence --------------------------------------------------------------------------
def load() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        local_subscribers.update(c.upper() for c in json.loads((DATA / "subscribers.json").read_text()))
    except (OSError, ValueError):
        pass
    apply_subscribers()
    load_names()
    try:
        saved = json.loads((DATA / "connection.json").read_text())
        conn.update({k: str(saved[k]) for k in conn if isinstance(saved.get(k), str)})
        conn["region"] = register_list.region_of(conn["region"])
        source["url"], uplink.url, uplink.key = conn["tmv71_ws"], conn["hub_ws"], conn["hub_key"]
        load_names()                 # the saved region may have another register
    except (OSError, ValueError, AttributeError):
        pass
    try:
        stored = json.loads((DATA / "settings.json").read_text())
        settings["full_names"] = stored.get("full_names") is True
        days = stored.get("keep_days")
        if isinstance(days, int) and not isinstance(days, bool) and 1 <= days <= KEEP_MAX:
            settings["keep_days"] = history.keep_days = days
        saved = stored.get("relays") or {}
        settings["relays"] = {str(f): str(c).upper() for f, c in saved.items()
                              if FREQUENCY_RE.match(str(f)) and protocol.is_call(str(c).upper())}
    except (OSError, ValueError, AttributeError):
        pass
    try:
        apply_lora({**lora_radio.DEFAULTS, "sender": state.sender, **json.loads((DATA / "lora.json").read_text())})
    except (OSError, ValueError, AttributeError) as e:
        if not isinstance(e, OSError):
            log.warning("lora.json: %s", e)
        apply_lora({**lora_radio.DEFAULTS, "sender": state.sender})
    try:
        # what was recognised before the restart: back into the list, without raising calls again
        channel.load(DATA, time.time())
        for r in history.load(DATA)[-state.feed.maxlen:]:
            state.feed.appendleft(Recognition(ts=float(r["ts"]), call=str(r["call"]), conf=float(r.get("conf", 0)),
                                              valid=bool(r.get("valid", True)), name=str(r.get("name", "")),
                                              city=str(r.get("city", ""))))
    except (OSError, ValueError, TypeError, KeyError):
        pass
    try:
        lines = (DATA / "calls.jsonl").read_text().splitlines()[-state.calls.maxlen:]
        for line in lines:
            state.calls.appendleft(Call(**json.loads(line)))
    except (OSError, ValueError, TypeError):
        pass


def save_subscribers() -> None:
    (DATA / "subscribers.json").write_text(json.dumps(sorted(local_subscribers)))


def shown_name(call: str) -> str:
    """The name the hub and the apps get for a call sign: the first name, or the whole name from the
    register if the dashboard allows it."""
    name = names.get(call, "")
    return name if settings["full_names"] else name.split(" ")[0]


def lookup(call: str) -> dict:
    """Answer to the hub when somebody registers: whether the call sign is in the register. Without a
    register nothing is said, and the hub turns the registration down for now."""
    load_names()
    return {"known": call in names or call in classes, "name": shown_name(call)} if names else {}


def last_called() -> dict:
    """For every subscriber the last call for it, from the calls kept on disk: when and by whom."""
    found: dict = {}
    for ts, target, source in reversed(history.calls):
        if target in state.subscribers and target not in found:
            found[target] = {"ts": ts, "source": source}
            if len(found) == len(state.subscribers):
                break
    return found


def publish() -> None:
    msg = snapshot()
    uplink.report({"connected": source["connected"], "asr_enabled": bool(source["asr_enabled"]),
                   "asr_ready": bool(source["asr_ready"]), "repeater": repeater(),
                   "frequency": radio["frequency"]},
                  [{"call": h["call"], "last": h["last"], "conf": app_conf(h["conf"]), "cls": classes.get(h["call"], ""),
                    "name": shown_name(h["call"])} for h in msg["heard"]],
                  {c: shown_name(c) for c in sorted(hub_subscribers)})
    calls = [h["call"] for h in msg["heard"]]
    if calls != lora.heard and lora.settings["module"] == "remote":
        unit_send({"t": "heard", "calls": calls[:protocol.LIST_MAX]})
    lora.heard = calls
    send(msg)


def send(msg: dict) -> None:
    for q in list(clients):
        if q.full():
            q.get_nowait()
        q.put_nowait(msg)


def publish_local() -> None:
    """The state to the dashboards only: nothing changed that the hub would want to know."""
    send(snapshot())


def snapshot() -> dict:
    return {"now": time.time(), "started": started, "source": source, "simulate": SIMULATE,
            "sender": state.sender, "repeater": repeater(), "frequency": radio["frequency"], "relays": settings["relays"],
            "privacy": {"full_names": settings["full_names"], "keep_days": settings["keep_days"]}, **state.snapshot(),
            "local_subscribers": sorted(local_subscribers),
            "last_called": last_called(),
            "subscriber_names": {c: names[c] for c in state.subscribers if c in names},
            "hub": {"configured": uplink.configured, "connected": uplink.connected, "error": uplink.error,
                    "subscribers": sorted(hub_subscribers), "presence": uplink.presence, "seen": uplink.seen},
            # the station key is never handed out, only whether one is set
            "connection": {"tmv71_ws": conn["tmv71_ws"], "hub_ws": conn["hub_ws"], "hub_key_set": bool(conn["hub_key"]),
                           "source": conn["source"], "audio_device": conn["audio_device"],
                           "set_frequency": conn["frequency"], "audio_ready": audio_ready(), "region": conn["region"]},
            "register": register_status(), "version": __version__, "lora": {**lora.snapshot(), "key_set": unit_key() is not None, "firmware": unit_firmware(), "unit_error": unit_state["error"]}}


def take(r: Recognition) -> None:
    call = state.recognise(r)
    state.forget_before(r.ts - settings["keep_days"] * 86400)
    history.add_recognition(asdict(r))
    if call:
        with (DATA / "calls.jsonl").open("a") as f:
            f.write(json.dumps(asdict(call)) + "\n")
        history.add_call(call.ts, call.target, call.source)
        log.info("call: %s from %s", call.target, call.source)
        lora.call(call.target, call.source)          # on the air as well, if the transmitter is on
        uplink.call({"ts": call.ts, "target": call.target, "source": call.source,
                     "conf": app_conf(call.conf), "cls": classes.get(call.source, ""),
                     "source_name": shown_name(call.source)})
    publish()


# ---- tmv71-remote ---------------------------------------------------------------------------
async def follow() -> None:
    ctx = None
    url = conn["tmv71_ws"]
    if url.startswith("wss:"):
        # tmv71-remote uses a self-signed certificate; the link stays on this machine or the LAN
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    while True:
        try:
            async with websockets.connect(url, ssl=ctx, open_timeout=10) as ws:
                source.update(connected=True, since=time.time(), error="", overs=False)
                publish()
                async for raw in ws:
                    m = json.loads(raw)
                    if m.get("t") == "status":
                        source.update(asr_enabled=m.get("enabled"), asr_ready=m.get("ready"))
                        if m.get("overs"):
                            source["overs"] = True      # it reports whole overs, see logic.from_message
                        publish()
                        continue
                    for r in from_message(m, time.time(), source["overs"]):
                        source["last_event"] = time.time()
                        take(r)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - any failure means: wait and connect again
            source.update(connected=False, error=f"{type(e).__name__}: {e}"[:200])
            publish()
        await asyncio.sleep(5)


def radio_state(ctx) -> dict:
    """Asks tmv71-remote about the band whose audio reaches the recognition: its frequency, whether the
    squelch is open (the carrier) and the audio level. Reads only; what cannot be read stays empty or None."""
    import urllib.request
    base = conn["tmv71_ws"].replace("ws", "http", 1).split("/ws/")[0]
    tls = ctx if base.startswith("https:") else None
    found = {"frequency": "", "busy": None, "level": None}
    with urllib.request.urlopen(base + "/api/status", timeout=5, context=tls) as r:
        status = json.loads(r.read())
    if not status.get("connected"):
        return found
    for band in status.get("bands") or []:
        if band.get("band") == status.get("audio_band"):
            found["frequency"] = mhz(int(band.get("rx_freq") or 0))
            # while the station itself transmits there is no carrier to hear
            found["busy"] = bool(band.get("squelch_open")) and not status.get("transmitting")
    try:
        with urllib.request.urlopen(base + "/api/audio/status", timeout=5, context=tls) as r:
            audio_status = json.loads(r.read())
        if audio_status.get("connected") and isinstance(audio_status.get("rx_db"), (int, float)):
            found["level"] = float(audio_status["rx_db"])
    except Exception:  # noqa: BLE001 - an older tmv71-remote or no sound card: no level
        pass
    return found


def set_frequency() -> str:
    return conn["frequency"] if FREQUENCY_RE.match(conn["frequency"]) else ""


async def watch_radio() -> None:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False              # self-signed, as in follow()
    ctx.verify_mode = ssl.CERT_NONE
    last = saved = time.time()
    while True:
        now = time.time()
        try:
            if audio():
                # with the sound input there is no radio to ask: the frequency is the one that was set,
                # carrier and level come from the listener
                frequency = set_frequency()
            else:
                seen = await asyncio.to_thread(radio_state, ctx)
                frequency = seen["frequency"]
                channel.sample(now, seen["busy"], seen["level"], min(now - last, 5 * POLL_S))
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - not reachable or not understood: no frequency, nothing observed
            frequency = ""
            channel.busy = channel.level = None
        last = now
        if frequency != radio["frequency"]:
            radio["frequency"] = frequency
            publish()
        if now - saved >= CHANNEL_SAVE_S:
            saved = now
            await asyncio.to_thread(channel.save, now)
        await asyncio.sleep(POLL_S)


def listener():
    from .listen import Listener
    squelch = os.environ.get("HAMBIRD_AUDIO_SQUELCH", "-45")
    source.update(asr_enabled=True, asr_ready=False)
    command = os.environ.get("HAMBIRD_AUDIO_CMD") or f"arecord -q -D {conn['audio_device']} -f S16_LE -r 16000 -c 1 -t raw"
    return Listener(command, vosk_model(),
                    conn["region"], None if squelch.lower() == "off" else float(squelch),
                    heard_over, source, is_listed=lambda call: call in names,
                    on_level=lambda db, loud: channel.sample(time.time(), loud, db, .2),
                    cache_dir=str(DATA / "models"))


links: dict[str, asyncio.Task] = {}


def start_links() -> None:
    """(Re)starts the link to tmv71-remote and the one to the hub with the addresses in `conn`."""
    for task in links.values():
        task.cancel()
    source.update(url=conn["audio_device"] if audio() else conn["tmv71_ws"], kind=conn["source"],
                  connected=False, error="", overs=audio(), asr_enabled=None, asr_ready=None)
    uplink.url, uplink.key, uplink.connected, uplink.error = conn["hub_ws"], conn["hub_key"], False, ""
    if not uplink.configured:
        from_hub(set())          # no hub: the call signs it had registered no longer apply
    links["source"] = asyncio.create_task(listener().run() if audio() else follow())
    links["hub"] = asyncio.create_task(uplink.run())


@asynccontextmanager
async def lifespan(_: FastAPI):
    loop_ref["loop"] = asyncio.get_running_loop()
    load()
    start_links()
    radio_task = asyncio.create_task(watch_radio())
    unit_task = asyncio.create_task(unit_client())
    yield
    for task in [radio_task, unit_task, *links.values()]:
        task.cancel()
    channel.save(time.time())
    await asyncio.to_thread(lora.shutdown)


app = FastAPI(title="HamBird server", lifespan=lifespan)


class CallSign(BaseModel):
    call: str


class Relay(BaseModel):
    frequency: str
    call: str


class Privacy(BaseModel):
    full_names: bool | None = None
    keep_days: int | None = None


class Connection(BaseModel):
    tmv71_ws: str
    hub_ws: str = ""
    hub_key: str | None = None      # None or empty: keep the key that is set
    clear_key: bool = False
    source: str | None = None       # "tmv71" or "audio"; None: as it is
    audio_device: str | None = None
    frequency: str | None = None    # with the sound input: the frequency the receiver is on
    region: str | None = None       # "de" or "us": the country of the call signs; None: as it is


@app.get("/api/state")
async def get_state() -> dict:
    return snapshot()


@app.post("/api/subscribers")
async def add_subscriber(req: CallSign) -> dict:
    call = req.call.upper().strip()
    if not protocol.is_call(call):
        raise HTTPException(400, "not a call sign: A-Z, 0-9 and '/', at most 9 characters")
    load_names()
    if names and call not in names:       # only call signs of the register, as on the hub
        raise HTTPException(404, "this call sign is not in the register")
    local_subscribers.add(call)
    apply_subscribers()
    save_subscribers()
    publish()
    return {"subscribers": sorted(state.subscribers)}


@app.get("/api/timeline")
async def get_timeline(hours: int = 1, end: float | None = None) -> dict:
    """Calls and recognitions of `hours` up to now, or up to `end` when the dashboard has moved the range
    back: single marks up to a day, counts per interval beyond. With them, per bin, how long the carrier was
    there and the peak of the audio level."""
    if hours not in RANGES:
        raise HTTPException(400, "hours: one of " + ", ".join(str(h) for h in RANGES))
    now = time.time()
    found = history.timeline(hours, now, end)
    found["channel"] = channel.bins(found["from"], hours, RANGES[hours], now)
    found["channel"].update(now_busy=channel.busy, now_level=channel.level)
    return found


@app.post("/api/privacy")
async def set_privacy(req: Privacy) -> dict:
    """full_names: whether the whole name from the register is passed on to the hub and the apps, or the
    first name only. Used at once for the heard list and for the calls from now on; calls already delivered stay.
    keep_days: how long recognitions and calls are kept here. A shorter time deletes at once what is older."""
    if req.keep_days is not None and not 1 <= req.keep_days <= KEEP_MAX:
        raise HTTPException(400, f"keep_days: 1 to {KEEP_MAX}")
    if req.full_names is not None:
        settings["full_names"] = req.full_names
        log.info("full names to the apps: %s", "on" if req.full_names else "off")
    if req.keep_days is not None:
        settings["keep_days"] = history.keep_days = req.keep_days
        now = time.time()
        history.prune(now)
        state.forget_before(now - req.keep_days * 86400)
        log.info("recognitions and calls are kept for %d days", req.keep_days)
    (DATA / "settings.json").write_text(json.dumps(settings))
    publish()
    return {"full_names": settings["full_names"], "keep_days": settings["keep_days"]}


@app.post("/api/relays")
async def set_relay(req: Relay) -> dict:
    """One row of the table that names the repeater by the frequency the radio is on."""
    call, frequency = req.call.upper().strip(), req.frequency.strip().replace(",", ".")
    if "." in frequency:
        frequency = frequency.ljust(frequency.index(".") + 4, "0")       # 439.3 -> 439.300
    if not protocol.is_call(call):
        raise HTTPException(400, "not a call sign")
    if not FREQUENCY_RE.match(frequency):
        raise HTTPException(400, "not a frequency in MHz, e.g. 439.425")
    settings["relays"][frequency] = call
    (DATA / "settings.json").write_text(json.dumps(settings))
    publish()
    return {"relays": settings["relays"]}


@app.post("/api/register/load")
async def start_register() -> dict:
    """Loads the register of call signs from the Bundesnetzagentur. Only on request: the server does not
    call out by itself."""
    import importlib.util
    if loading["busy"]:
        raise HTTPException(409, "the register is being loaded")
    if importlib.util.find_spec("pypdf") is None:
        raise HTTPException(501, "pypdf is not installed")
    links["register"] = asyncio.create_task(load_register())
    return {"ok": True}


@app.get("/api/system")
async def get_system() -> dict:
    """The machine and the program, for the Hardware and Info tabs."""
    return {"version": __version__, "source": SOURCE, **await asyncio.to_thread(system.collect, str(DATA))}


@app.get("/api/audio-devices")
async def audio_devices() -> dict:
    """The sound inputs of this machine as `arecord -L` names them, for the choice in the dashboard."""
    try:
        proc = await asyncio.create_subprocess_exec("arecord", "-L", stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(proc.communicate(), 5)
    except (OSError, asyncio.TimeoutError):
        return {"devices": []}
    names_ = [line.strip() for line in out.decode(errors="replace").splitlines() if line and not line[0].isspace()]
    return {"devices": [n for n in names_ if DEVICE_RE.match(n)][:50]}


@app.post("/api/connection")
async def set_connection(req: Connection) -> dict:
    """Where the server reads the recognitions from and which hub it reports to. Saved in HAMBIRD_DATA and
    used at once. The station key can be set or cleared here, never read."""
    tmv71_ws, hub_ws, key = req.tmv71_ws.strip(), req.hub_ws.strip(), (req.hub_key or "").strip()
    if not WS_URL_RE.match(tmv71_ws) or len(tmv71_ws) > 300:
        raise HTTPException(400, "the address of tmv71-remote must start with ws:// or wss://")
    if hub_ws and (not WS_URL_RE.match(hub_ws) or len(hub_ws) > 300):
        raise HTTPException(400, "the address of the hub must start with ws:// or wss://")
    if len(key) > 200 or any(ord(c) < 33 or ord(c) > 126 for c in key):
        raise HTTPException(400, "the station key must not contain spaces or special characters")
    source_, device = req.source or conn["source"], (req.audio_device or conn["audio_device"]).strip()
    frequency = conn["frequency"] if req.frequency is None else req.frequency.strip().replace(",", ".")
    if "." in frequency:
        frequency = frequency.ljust(frequency.index(".") + 4, "0")
    if req.region is not None and req.region not in register_list.SOURCES:
        raise HTTPException(400, "the region must be de or us")
    if source_ not in ("tmv71", "audio"):
        raise HTTPException(400, "the source must be tmv71 or audio")
    if not DEVICE_RE.match(device):
        raise HTTPException(400, "not the name of a sound device")
    if frequency and not FREQUENCY_RE.match(frequency):
        raise HTTPException(400, "not a frequency in MHz, e.g. 439.425")
    conn.update(tmv71_ws=tmv71_ws, hub_ws=hub_ws, source=source_, audio_device=device, frequency=frequency,
                region=req.region or conn["region"])
    load_names()
    if req.clear_key:
        conn["hub_key"] = ""
    elif key:
        conn["hub_key"] = key
    path = DATA / "connection.json"
    path.touch(mode=0o600, exist_ok=True)      # it holds the station key
    path.chmod(0o600)
    path.write_text(json.dumps(conn))
    start_links()
    radio["frequency"] = set_frequency() if audio() else ""      # the radio is asked again within seconds
    publish()
    log.info("connection changed: tmv71-remote %s, hub %s", tmv71_ws, hub_ws or "none")
    return snapshot()["connection"]


@app.post("/api/lora")
async def set_lora(req: dict) -> dict:
    """The settings of the LoRa transmitter: any of the values of lora.DEFAULTS; what is not named stays. Saved
    in HAMBIRD_DATA and used at once: the radio is set up again."""
    unknown = [k for k in req if k not in lora_radio.DEFAULTS]
    if unknown:
        raise HTTPException(400, "unknown setting: " + ", ".join(sorted(unknown))[:100])
    try:
        values = lora_radio.check({**lora.settings, **req})
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e)) from None
    (DATA / "lora.json").write_text(json.dumps(values))
    await asyncio.to_thread(apply_lora, values)
    log.info("LoRa: %s, %.3f MHz, SF%d, %d Hz, %d dBm, sender %d, slot %d", "on" if values["enabled"] else "off",
             values["frequency"] / 1e6, values["sf"], values["bw"], values["power"], values["sender"], values["slot"])
    publish()
    return lora.snapshot()


class UnitKey(BaseModel):
    key: str = ""


@app.post("/api/lora/key")
async def new_unit_key(req: UnitKey | None = None) -> dict:
    """Sets the key shared with the transmitter unit. Without a key in the request a new one is made and
    returned, this once: it is entered into the unit and is not shown again. With one (64 hex digits, as a unit
    already has it) that key is taken, and not returned. A unit connected with the old key is disconnected."""
    given = (req.key if req else "").strip().lower()
    if given and not remote.KEY_RE.match(given):
        raise HTTPException(422, "the key is 64 hex digits")
    key = given or secrets.token_hex(32)
    path = DATA / "transmitter.key"
    path.write_text(key + "\n")
    path.chmod(0o600)
    unit_retry()
    log.info("transmitter unit: %s", "key entered" if given else "new key")
    publish_local()
    return {"ok": True} if given else {"key": key}


@app.post("/api/lora/firmware")
async def send_unit_firmware() -> dict:
    """Tells the unit connected to fetch the firmware this server has. The unit stops transmitting, fetches
    and checks the files, restarts, and goes back to its old firmware if the new one does not reach the server."""
    if lora.unit is None:
        raise HTTPException(409, "no transmitter unit is connected")
    found = remote.firmware(UNIT_FIRMWARE, lora.unit.get("image", ""))
    if not found:
        raise HTTPException(404, "no firmware for the unit on this server")
    unit_send({"t": "ota", **found})
    log.info("transmitter unit: firmware %s offered, %d files", found["version"], len(found["files"]))
    return {"ok": True, "version": found["version"]}


class LoraCall(BaseModel):
    target: str
    source: str = "TEST"


@app.post("/api/lora/test-call")
async def lora_test_call(req: LoraCall) -> dict:
    """Puts one call frame on the air in the next slot, once, to try a receiver. Not stored, and not sent to
    the hub or the apps."""
    target, source_ = req.target.upper().strip(), req.source.upper().strip()
    if not protocol.is_call(target) or not protocol.is_call(source_):
        raise HTTPException(400, "not a call sign: A-Z, 0-9 and '/', at most 9 characters")
    if lora.status["state"] != "ready":
        raise HTTPException(409, "the LoRa transmitter is not running")
    if not lora.settings["transmit"] or not lora.settings["beacon"]:
        raise HTTPException(409, "sending is switched off")
    lora.call(target, source_, 1)
    log.info("LoRa test call: %s from %s", target, source_)
    publish_local()
    return {"ok": True, "at": lora.status["next"]}


@app.delete("/api/relays/{frequency}")
async def remove_relay(frequency: str) -> dict:
    settings["relays"].pop(frequency, None)
    (DATA / "settings.json").write_text(json.dumps(settings))
    publish()
    return {"relays": settings["relays"]}


@app.delete("/api/subscribers/{call:path}")
async def remove_subscriber(call: str) -> dict:
    """Removes a subscriber. One that registered through the app is deleted on the hub as well, with all
    its devices; the hub then sends its list again, and the app has to register anew."""
    call = call.upper().strip()
    if call in hub_subscribers:
        if not uplink.connected:
            raise HTTPException(503, "the hub is not connected")
        uplink.unregister(call)
        log.info("registration of %s deleted on the hub", call)
    local_subscribers.discard(call)
    apply_subscribers()
    save_subscribers()
    publish()
    return {"subscribers": sorted(state.subscribers)}


@app.delete("/api/lists/{which}")
async def clear_list(which: str) -> dict:
    """Empties one list of the dashboard for good. "recognitions" and "calls" are deleted on disk as well,
    so they stay empty after a restart and their marks leave the timeline; "heard" lives in memory only.
    Calls the hub already holds for the apps are not touched: it drops them itself after 24 hours."""
    if which not in ("recognitions", "heard", "calls"):
        raise HTTPException(404, "no such list")
    state.clear(which)
    if which == "recognitions":
        history.clear_recognitions()
    elif which == "calls":
        history.clear_calls()
    log.info("list %s cleared", which)
    publish()
    return {"cleared": which}


@app.post("/api/test-call")
async def test_call(req: CallSign) -> dict:
    """Sends a test call to one subscriber through the hub, to see that the app is alerted. It is marked
    as a test, and neither stored nor counted anywhere."""
    call = req.call.upper().strip()
    if call not in state.subscribers:
        raise HTTPException(404, "not a subscriber")
    if not uplink.configured:
        raise HTTPException(409, "no hub configured")
    if not uplink.connected:
        raise HTTPException(503, "the hub is not reachable")
    uplink.call({"ts": time.time(), "target": call, "source": "TEST", "source_name": "Dashboard", "test": True})
    log.info("test call for %s", call)
    return {"ok": True, "target": call}


@app.post("/api/simulate")
async def simulate(req: CallSign) -> dict:
    """Feeds a recognition as if tmv71-remote had heard it. Only with HAMBIRD_SIMULATE=1."""
    if not SIMULATE:
        raise HTTPException(403, "simulation is switched off")
    take(Recognition(time.time(), req.call, 1.0, True, names.get(req.call.upper().strip(), "Test"), ""))      # the name as a real one has it
    return {"ok": True}


@app.websocket("/ws")
async def ws_state(ws: WebSocket) -> None:
    await ws.accept()
    q: asyncio.Queue = asyncio.Queue(maxsize=8)
    clients.add(q)
    try:
        await ws.send_json(snapshot())
        while True:
            try:
                await ws.send_json(await asyncio.wait_for(q.get(), timeout=20))
            except asyncio.TimeoutError:
                await ws.send_json(snapshot())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        clients.discard(q)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
