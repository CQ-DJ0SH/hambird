"""From spelled words to call signs: the part of the stand-alone recognition that needs no audio
and no speech model, so it can be tested as it is.

Call signs are read out in the international spelling alphabet with the digits of the country:
"Delta Juliett null Sierra Hotel" is DJ0SH. The speech model is restricted to exactly these words
(see `grammar`), which keeps it reliable on noisy FM voice. The words it returns are mapped back
to letters and digits here, and the call signs are taken out of that string in the order spoken.
The tables and the method are those of tmv71-remote, so both sources behave alike.
"""
from __future__ import annotations

import json
import math
import re

# Where the small German model lacks the canonical spelling, a word of its vocabulary that sounds
# the same stands in: foxtrot -> foxtrott, juliett -> julia/julius, x-ray -> "x" and "ray".
_DE_WORDS = {
    "alpha": "A", "alfa": "A", "bravo": "B", "charlie": "C", "delta": "D", "echo": "E", "foxtrott": "F",
    "fox": "F", "golf": "G", "hotel": "H", "india": "I", "julia": "J", "julius": "J", "kilo": "K",
    "lima": "L", "mike": "M", "november": "N", "oscar": "O", "papa": "P", "québec": "Q", "romeo": "R",
    "sierra": "S", "tango": "T", "uniform": "U", "victor": "V", "viktor": "V", "whiskey": "W",
    "whisky": "W", "x": "X", "ray": "X", "yankee": "Y", "zulu": "Z",
    "null": "0", "eins": "1", "zwei": "2", "zwo": "2", "drei": "3", "vier": "4", "fünf": "5",
    "sechs": "6", "sieben": "7", "acht": "8", "neun": "9",
}
_US_WORDS = {
    "alpha": "A", "alfa": "A", "bravo": "B", "charlie": "C", "delta": "D", "echo": "E", "foxtrot": "F",
    "fox": "F", "golf": "G", "hotel": "H", "india": "I", "juliet": "J", "juliette": "J", "kilo": "K",
    "lima": "L", "mike": "M", "november": "N", "oscar": "O", "papa": "P", "quebec": "Q", "romeo": "R",
    "sierra": "S", "tango": "T", "uniform": "U", "victor": "V", "whiskey": "W", "whisky": "W", "x": "X",
    "ray": "X", "yankee": "Y", "zulu": "Z",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "niner": "9",
}
# German call signs, pinned to the blocks the Bundesnetzagentur assigns: always five or six
# characters. US call signs: no four-character reads with a single-letter prefix.
_DE_CALL = r"D(?:A[0-24-8]|[BCDFGHJKLMNO][0-9]|P[0-28]|R[1-6])[A-Z]{2,3}"
_US_CALL = r"(?:(?:[KNW][A-Z]|A[A-L])[0-9][A-Z]{1,3}|[KNW][0-9][A-Z]{2,3})"

GROUP_GAP_S = 0.9         # a pause this long between two words starts a new group of spelling
# Word boundaries differ a little between the alternatives of one utterance: a word counts as inside
# the time of a call sign when its middle lies within it, give or take this much.
SPAN_SLACK_S = 0.05
N_ALTERNATIVES = 10       # hypotheses to ask the model for; the right call sign is often not the first


class Region:
    def __init__(self, code: str, model: str, words: dict, call: str) -> None:
        self.code, self.model, self.words = code, model, words
        self.call_re = re.compile(call)
        # the spelling words plus "[unk]", which absorbs everything else that is said
        self.grammar = json.dumps(list(words) + ["[unk]"], ensure_ascii=False)


REGIONS = {"de": Region("de", "vosk-model-small-de-0.15", _DE_WORDS, _DE_CALL),
           "us": Region("us", "vosk-model-small-en-us-0.15", _US_WORDS, _US_CALL)}


def region(code: str = "") -> Region:
    return REGIONS.get((code or "de").lower(), REGIONS["de"])


def _tile(s: str, call_re) -> list | None:
    """Splits `s` into call signs standing back to back that cover it completely, else None:
    "DN6YIDN6YI" is DN6YI twice, not DN6YID and a rest."""
    memo: dict = {len(s): []}

    def solve(i: int):
        if i not in memo:
            memo[i] = None
            for k in (6, 5, 4):
                if i + k <= len(s) and call_re.fullmatch(s[i:i + k]):
                    rest = solve(i + k)
                    if rest is not None:
                        memo[i] = [(i, i + k)] + rest
                        break
        return memo[i]

    return solve(0)


def _letters(hyp: dict, reg: Region) -> list:
    items = []                                   # (character, confidence, start, end) per spelling word
    for w in hyp.get("result") or []:
        word = w.get("word", "")
        ch = reg.words.get(word)
        if not ch or (word == "ray" and items and items[-1][0] == "X"):      # "x ray" is one X
            continue
        items.append((ch, float(w.get("conf", 1.0)), float(w.get("start", 0.0)), float(w.get("end", 0.0))))
    return items


def _calls_of(hyp: dict, reg: Region, min_conf: float) -> list[tuple[str, float, float, float]]:
    """The call signs of one hypothesis as (call sign, confidence per word, start, end)."""
    groups: list[list] = []
    for it in _letters(hyp, reg):
        if groups and it[2] - groups[-1][-1][3] <= GROUP_GAP_S:
            groups[-1].append(it)
        else:
            groups.append([it])
    out = []
    for g in groups:
        s = "".join(i[0] for i in g)
        spans = _tile(s, reg.call_re) or [(m.start(), m.end()) for m in reg.call_re.finditer(s)]
        for a, b in spans:
            conf = sum(i[1] for i in g[a:b]) / (b - a)
            if conf >= min_conf and (not out or out[-1][0] != s[a:b]):       # said twice in one breath: once
                out.append((s[a:b], conf, g[a][2], g[b - 1][3]))
    return out


def _shares(alts: list) -> list[float] | None:
    """How likely each alternative is, as shares that add up to 1, or None without scores.

    With alternatives switched on the speech model gives no confidence per word, only a score per
    alternative on a logarithmic scale. The shares these scores stand for match what the model
    reports per word without alternatives."""
    scores = [a.get("confidence") for a in alts]
    if not all(isinstance(x, (int, float)) for x in scores):
        return None
    top = max(scores)
    weights = [math.exp(x - top) for x in scores]
    total = sum(weights)
    return [w / total for w in weights]


def _agreement(alts: list, reg: Region, call: str, t0: float, t1: float) -> float | None:
    """Confidence of a call sign spoken from t0 to t1: the share of the alternatives that read the
    same characters in that time, each weighted by how likely it is. A word an alternative heard
    before or after the call sign does not count against it. None without scores."""
    shares = _shares(alts)
    if shares is None:
        return None
    return sum(share for share, alt in zip(shares, alts)
               if "".join(ch for ch, _c, a, b in _letters(alt, reg) if t0 - SPAN_SLACK_S <= (a + b) / 2 <= t1 + SPAN_SLACK_S) == call)


def calls_in(result: dict, reg: Region, min_conf: float = 0.55, is_listed=None) -> list[tuple[str, float]]:
    """Every call sign of one utterance in the order spoken, from what the speech model returned.
    They come from a single hypothesis, so that the order is the spoken one: the one with the most
    call signs of the register (`is_listed`), then the most call signs, then the more likely one.

    The confidence of a call sign is how far the alternatives agree on it (see `_agreement`): 1.0
    when all read it, less when some heard other characters. `min_conf` only applies to the
    confidence per word, which the model gives without alternatives."""
    alts = result.get("alternatives") or [result]
    best, best_key = [], None
    for rank, alt in enumerate(alts):
        calls = _calls_of(alt, reg, min_conf)
        if not calls:
            continue
        key = (sum(1 for c, *_ in calls if is_listed and is_listed(c)), len(calls), -rank)
        if best_key is None or key > best_key:
            best, best_key = calls, key
    out = []
    for call, conf, t0, t1 in best:
        agreed = _agreement(alts, reg, call, t0, t1)
        out.append((call, conf if agreed is None else agreed))
    return out


def correct(call: str, listed) -> str:
    """A six-character read that is not in the register but one spurious letter away from an entry
    is that entry: first without its last character (speech that followed), else the one way to
    drop a letter of the suffix. `listed` is the set of the register; empty means: no register."""
    if len(call) == 6 and listed and call not in listed:
        if call[:5] in listed:
            return call[:5]
        found = [a for a in {call[:i] + call[i + 1:] for i in range(3, 6)} if a in listed]
        if len(found) == 1:
            return found[0]
    return call
