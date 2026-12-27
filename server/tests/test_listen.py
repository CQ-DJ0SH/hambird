import asyncio
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path

from hambird_server import spelling
from hambird_server.listen import Listener, level_db


def words(text: str) -> dict:
    """What the speech model returns for these words; "|" is a pause of two seconds."""
    t, out = 0.0, []
    for w in text.split():
        if w == "|":
            t += 2
            continue
        out.append({"word": w, "conf": 0.9, "start": t, "end": t + 0.3})
        t += 0.4
    return {"text": text, "result": out}


class Spelling(unittest.TestCase):
    de = spelling.region("de")

    def test_two_call_signs_in_one_breath_keep_their_order(self):
        heard = words("delta julia null sierra hotel [unk] delta oscar eins yankee mike")
        self.assertEqual([c for c, _ in spelling.calls_in({"alternatives": [heard]}, self.de)], ["DJ0SH", "DO1YM"])

    def test_the_hypothesis_with_more_listed_call_signs_wins(self):
        short, full = words("delta oscar eins yankee"), words("delta oscar eins yankee mike | delta julia null sierra hotel")
        got = spelling.calls_in({"alternatives": [short, full]}, self.de, is_listed=lambda c: c == "DJ0SH")
        self.assertEqual([c for c, _ in got], ["DO1YM", "DJ0SH"])

    def test_a_call_sign_said_twice_counts_once_and_x_ray_is_one_letter(self):
        twice = words("delta november sechs yankee india delta november sechs yankee india")
        self.assertEqual([c for c, _ in spelling.calls_in(twice, self.de)], ["DN6YI"])
        self.assertEqual([c for c, _ in spelling.calls_in(words("delta lima eins x ray alpha"), self.de)], ["DL1XA"])

    def test_confidence_is_the_share_of_the_alternatives_that_read_the_call_sign(self):
        # scores as the speech model gave them for a noisy "DJ0SH": two alternatives heard "neun"
        scores = [(124.04, "delta julia neun sierra hotel"), (123.33, "delta julia null sierra hotel"),
                  (122.2, "delta julius neun sierra hotel"), (121.5, "delta julius null sierra hotel")]
        alts = [dict(words(text), confidence=score) for score, text in scores]
        got = spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: c == "DJ0SH")
        self.assertEqual([c for c, _ in got], ["DJ0SH"])
        self.assertAlmostEqual(got[0][1], 0.33, places=2)
        agreed = spelling.calls_in({"alternatives": [dict(a, result=alts[1]["result"]) for a in alts]}, self.de)
        self.assertAlmostEqual(agreed[0][1], 1.0)

    def test_a_word_after_the_call_sign_does_not_lower_its_confidence(self):
        # the likelier alternative heard one more word: both read DL2YP where it was spoken
        longer, exact = dict(words("delta lima zwei yankee papa tango"), confidence=50.0), dict(words("delta lima zwei yankee papa"), confidence=47.0)
        got = spelling.calls_in({"alternatives": [longer, exact]}, self.de, is_listed=lambda c: c == "DL2YP")
        self.assertEqual([c for c, _ in got], ["DL2YP"])
        self.assertAlmostEqual(got[0][1], 1.0)

    def test_without_scores_the_confidence_per_word_stays(self):
        heard = words("delta julia null sierra hotel")
        for w in heard["result"]:
            w["conf"] = 0.8
        self.assertAlmostEqual(spelling.calls_in(heard, self.de)[0][1], 0.8)

    def test_of_two_listed_readings_the_one_the_alternatives_agree_on_wins(self):
        # as recorded: most alternatives end in another word after DL7AF, one reads the listed DL7AFL
        alts = [dict(words("delta lima sieben alfa foxtrott tango"), confidence=304.2),
                dict(words("delta lima sieben alfa foxtrott lima"), confidence=302.5),
                dict(words("delta lima sieben alfa foxtrott"), confidence=300.0)]
        got = spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: c in ("DL7AF", "DL7AFL"))
        self.assertEqual([c for c, _ in got], ["DL7AF"])
        self.assertGreater(got[0][1], 0.9)

    def test_a_sixth_character_most_alternatives_heard_counts(self):
        alts = [dict(words("delta golf eins romeo papa hotel"), confidence=260.6), dict(words("delta golf eins romeo papa"), confidence=258.5)]
        got = spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: c in ("DG1RP", "DG1RPH"))
        self.assertEqual([c for c, _ in got], ["DG1RPH"])

    def test_a_listed_reading_far_down_is_found_and_its_confidence_is_low(self):
        alts = [dict(words("delta golf kilo foxtrott julius"), confidence=93.5)] * 5 + [dict(words("delta golf vier foxtrott echo julius"), confidence=90.0)]
        got = spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: c == "DG4FEJ")
        self.assertEqual([c for c, _ in got], ["DG4FEJ"])
        self.assertLess(got[0][1], 0.1)

    def test_the_wider_search_is_set_beside_the_model_not_in_it(self):
        with tempfile.TemporaryDirectory() as d:
            model = os.path.join(d, "model"); os.makedirs(os.path.join(model, "conf")); os.makedirs(os.path.join(model, "am"))
            with open(os.path.join(model, "conf", "model.conf"), "w") as f:
                f.write("--beam=10.0\n--lattice-beam=2.0\n")
            wide = spelling.wide_model(model, os.path.join(d, "cache"))
            self.assertIn("--lattice-beam=4.0", Path(wide, "conf", "model.conf").read_text())
            self.assertIn("--lattice-beam=2.0", Path(model, "conf", "model.conf").read_text())
            self.assertTrue(os.path.samefile(os.path.join(wide, "am"), os.path.join(model, "am")))
            self.assertEqual(spelling.wide_model(model, os.path.join(d, "cache")), wide)                # again: nothing breaks
            self.assertEqual(spelling.wide_model(os.path.join(d, "none"), os.path.join(d, "cache")), os.path.join(d, "none"))

    def test_a_lost_leading_delta_is_put_back_if_most_alternatives_heard_the_rest(self):
        alts = [dict(words("hotel sieben bravo golf"), confidence=173.2), dict(words("hotel sieben bravo golf"), confidence=172.9),
                dict(words("hotel sieben bravo"), confidence=170.0)]
        got = spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: c == "DH7BG")
        self.assertEqual([c for c, _ in got], ["DH7BG"])
        self.assertAlmostEqual(got[0][1], 0.49, places=2)                          # the guessed letter halves it
        self.assertEqual(spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: False), [])
        self.assertEqual(spelling.calls_in({"alternatives": alts}, self.de), [])   # no register: no guessing

    def test_a_rare_reading_does_not_get_a_leading_delta(self):
        # as recorded: one unlikely alternative read "D4FJ", and DD4FJ is in the register
        alts = [dict(words("delta golf kilo foxtrott julius"), confidence=93.5), dict(words("delta vier foxtrott julius"), confidence=89.5)]
        got = spelling.calls_in({"alternatives": alts}, self.de, is_listed=lambda c: c == "DD4FJ")
        self.assertNotIn("DD4FJ", [c for c, _ in got])

    def test_plain_speech_and_unassigned_blocks_are_no_call_signs(self):
        self.assertEqual(spelling.calls_in(words("[unk] [unk] hotel"), self.de), [])
        self.assertEqual(spelling.calls_in(words("delta echo eins alpha bravo"), self.de), [])      # DE1AB: no such block

    def test_one_spurious_letter_is_corrected_against_the_register(self):
        self.assertEqual(spelling.correct("DA1XYP", {"DA1XY"}), "DA1XY")
        self.assertEqual(spelling.correct("DO1XRO", {"DO1XO"}), "DO1XO")
        self.assertEqual(spelling.correct("DO1XRO", set()), "DO1XRO")


class FakeModel:
    """Stands in for the speech model: returns one utterance when the over ends."""
    def AcceptWaveform(self, pcm):
        return False

    def FinalResult(self):
        return json.dumps({"alternatives": [words("delta julia null sierra hotel [unk] delta oscar eins yankee mike")]})


class Listening(unittest.TestCase):
    def test_level(self):
        self.assertLess(level_db(b"\0" * 6400), -80)
        self.assertGreater(level_db(struct.pack("<h", 16000) * 3200), -10)

    def test_an_over_is_handed_on_when_the_audio_falls_silent(self):
        loud, quiet = struct.pack("<h", 8000) * 16000, b"\0" * 32000        # one second of each
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(quiet + loud + quiet * 2)
        overs, status = [], {}
        listener = Listener(f"cat {f.name}", "no-model", "de", -45.0, overs.append, status)
        listener._rec = FakeModel()

        async def run():
            task = asyncio.create_task(listener.run())
            for _ in range(100):
                if overs and status.get("connected") is False:
                    break
                await asyncio.sleep(0.05)
            task.cancel()

        asyncio.run(run())
        os.unlink(f.name)
        self.assertEqual([[c for c, _ in over] for over in overs], [["DJ0SH", "DO1YM"]])
        self.assertFalse(status["connected"])          # the command ended: the source says so


if __name__ == "__main__":
    unittest.main()
