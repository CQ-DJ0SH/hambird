"""Stand-alone recognition: listens to a sound card and recognises spelled call signs itself, for
installations without tmv71-remote. The audio of the receiver (speaker or line output) goes into
a sound input of this machine; a command such as `arecord` delivers it as 16 kHz mono samples.

Needs the package `vosk` and a model directory (vosk-model-small-de-0.15); both are only loaded
when this source is switched on, so the server runs without them otherwise.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import shlex
from array import array
from typing import Callable

from . import spelling

log = logging.getLogger("hambird.listen")

RATE = 16000
CHUNK = RATE // 5 * 2          # 0.2 s of 16-bit samples
HANG_CHUNKS = 4                # keep listening this long after the level dropped: the end of a word


def level_db(pcm: bytes) -> float:
    """Level of a block of 16-bit samples in dB below full scale."""
    samples = array("h", pcm[:len(pcm) // 2 * 2])
    if not samples:
        return -100.0
    rms = math.sqrt(sum(x * x for x in samples) / len(samples))
    return 20 * math.log10(max(rms, 1.0) / 32768)


class Listener:
    """Reads audio from `command`, feeds it to the speech model while the level is above
    `squelch_db` (None: always) and hands every utterance's call signs to `on_over`."""

    def __init__(self, command: str, model_dir: str, region: str, squelch_db: float | None,
                 on_over: Callable[[list], None], status: dict, is_listed=None, on_level=None,
                 cache_dir: str | None = None) -> None:
        self.command, self.model_dir, self.region = command, model_dir, spelling.region(region)
        self.squelch_db, self.on_over, self.status, self.is_listed = squelch_db, on_over, status, is_listed
        self.on_level = on_level        # told the level of every block and whether it opened the squelch
        self.cache_dir = cache_dir      # room for the model's settings with the wider search, see spelling.wide_model
        self._rec = None

    def _load(self) -> None:
        from vosk import KaldiRecognizer, Model, SetLogLevel       # only needed for this source
        SetLogLevel(-1)
        self._rec = KaldiRecognizer(Model(spelling.wide_model(self.model_dir, self.cache_dir) if self.cache_dir else self.model_dir), RATE, self.region.grammar)
        self._rec.SetWords(True)
        self._rec.SetMaxAlternatives(spelling.N_ALTERNATIVES)

    def _feed(self, pcm: bytes) -> list:
        if self._rec.AcceptWaveform(pcm):
            return spelling.calls_in(json.loads(self._rec.Result()), self.region, is_listed=self.is_listed)
        return []

    def _flush(self) -> list:
        return spelling.calls_in(json.loads(self._rec.FinalResult()), self.region, is_listed=self.is_listed)

    async def run(self) -> None:
        while True:
            proc = None
            try:
                if self._rec is None:
                    await asyncio.to_thread(self._load)
                    self.status.update(asr_ready=True)
                    log.info("speech model loaded from %s", self.model_dir)
                proc = await asyncio.create_subprocess_exec(*shlex.split(self.command), stdout=asyncio.subprocess.PIPE,
                                                            stderr=asyncio.subprocess.PIPE)
                self.status.update(connected=True, error="")
                hang, open_ = 0, False
                while True:
                    pcm = await proc.stdout.readexactly(CHUNK)
                    db = level_db(pcm)
                    loud = self.squelch_db is None or db > self.squelch_db
                    if self.on_level:
                        self.on_level(db, None if self.squelch_db is None else loud)
                    hang = HANG_CHUNKS if loud else max(hang - 1, 0)
                    calls = []
                    if loud or hang:
                        open_ = True
                        calls = await asyncio.to_thread(self._feed, pcm)
                    elif open_:                       # the over ended: what is left in the model comes out
                        open_ = False
                        calls = await asyncio.to_thread(self._flush)
                    if calls:
                        self.on_over(calls)
            except asyncio.CancelledError:
                if proc and proc.returncode is None:
                    proc.kill()
                raise
            except Exception as e:  # noqa: BLE001 - no model, no sound card, the command ended: say so and try again
                detail = ""
                if proc and isinstance(e, asyncio.IncompleteReadError):
                    detail = (await proc.stderr.read()).decode(errors="replace").strip().splitlines()[-1:] or [""]
                    detail = detail[0]
                self.status.update(connected=False, error=(detail or f"{type(e).__name__}: {e}")[:200])
                log.warning("audio source: %s", self.status["error"])
                if proc and proc.returncode is None:
                    proc.kill()
            await asyncio.sleep(10)
