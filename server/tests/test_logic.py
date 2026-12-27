import unittest

from hambird_server import protocol
from hambird_server.logic import Recognition, State, app_conf, from_message


class Protocol(unittest.TestCase):
    def test_call_frame_matches_firmware_layout(self):
        f = protocol.build_call(1, 2, "DL1XYZ", "DB0SP")
        self.assertEqual(len(f), 14)
        self.assertEqual(f[0], 0x20)
        self.assertEqual(f[1], 0x12)

    def test_pack_is_base38_padded_right(self):
        self.assertEqual(int.from_bytes(protocol.pack_call("A"), "big"), 38 ** 8)
        self.assertFalse(protocol.is_call("not a call"))
        self.assertFalse(protocol.is_call("ABCDEFGHIJ"))

    def test_broadcast(self):
        f = protocol.build_broadcast(1, 0, ["DJ0SH", "DL1ABC"])
        self.assertEqual((f[0], f[2], len(f)), (0x30, 2, 3 + 12))


class Calls(unittest.TestCase):
    def state(self):
        return State(subscribers={"DJ0SH"})

    def test_subscriber_named_first(self):
        s = self.state()
        self.assertIsNone(s.recognise(Recognition(100, "DJ0SH")))
        c = s.recognise(Recognition(105, "DL1ABC", name="Anna"))
        self.assertEqual((c.target, c.source, c.source_name), ("DJ0SH", "DL1ABC", "Anna"))
        self.assertEqual(bytes.fromhex(c.frame), protocol.build_call(1, 0, "DJ0SH", "DL1ABC"))

    def test_subscriber_named_second(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        c = s.recognise(Recognition(110, "DJ0SH"))
        self.assertEqual((c.target, c.source), ("DJ0SH", "DL1ABC"))

    def test_no_subscriber_no_call(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        self.assertIsNone(s.recognise(Recognition(105, "DL2DEF")))
        self.assertEqual(len(s.heard), 2)

    def test_too_far_apart(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        self.assertIsNone(s.recognise(Recognition(125, "DJ0SH")))

    def test_repeat_is_suppressed_then_allowed(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC")); self.assertIsNotNone(s.recognise(Recognition(105, "DJ0SH")))
        s.recognise(Recognition(160, "DL1ABC")); self.assertIsNone(s.recognise(Recognition(165, "DJ0SH")))
        s.recognise(Recognition(500, "DL1ABC")); self.assertIsNotNone(s.recognise(Recognition(505, "DJ0SH")))

    def test_an_over_with_two_call_signs_is_a_call(self):
        """What a current tmv71-remote sends for "DJ0SH from DO1YM", the station's own call included."""
        s = State(subscribers={"DJ0SH"})
        over = {"t": "over", "calls": [{"call": "DJ0SH", "conf": 0.9, "valid": True, "name": "Joerg"},
                                       {"call": "DO1YM", "conf": 0.8, "valid": True, "name": "Yvonne"}]}
        calls = [s.recognise(r) for r in from_message(over, 1000.0, True)]
        self.assertIsNone(calls[0])
        self.assertEqual((calls[1].target, calls[1].source, calls[1].source_name, calls[1].conf),
                         ("DJ0SH", "DO1YM", "Yvonne", 0.8))

    def test_single_reports_are_skipped_once_overs_arrive(self):
        single = {"t": "callsign", "call": "DO1YM", "conf": 0.8, "valid": True}
        self.assertEqual([r.call for r in from_message(single, 1.0, False)], ["DO1YM"])
        self.assertEqual(from_message(single, 1.0, True), [])
        self.assertEqual(from_message({"t": "idle"}, 1.0, True), [])
        self.assertEqual(from_message({"t": "over", "calls": []}, 1.0, True), [])

    def test_invalid_recognition_is_only_logged(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        self.assertIsNone(s.recognise(Recognition(102, "DJ0SH", valid=False)))
        self.assertEqual(len(s.feed), 2)
        self.assertNotIn("DJ0SH", s.heard)

    def test_lists_are_cleared_one_at_a_time(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        self.assertIsNotNone(s.recognise(Recognition(102, "DJ0SH")))
        s.clear("heard")
        self.assertEqual((len(s.heard), len(s.feed), len(s.calls)), (0, 2, 1))
        s.clear("recognitions")
        self.assertEqual((len(s.feed), len(s.calls)), (0, 1))
        s.clear("calls")
        self.assertEqual(s.snapshot()["calls"], [])
        self.assertRaises(ValueError, s.clear, "subscribers")

    def test_old_entries_leave_the_lists_shown(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        s.recognise(Recognition(102, "DJ0SH"))
        s.recognise(Recognition(5000, "DK5XYZ"))
        s.forget_before(1000)
        self.assertEqual(([r.call for r in s.feed], len(s.calls)), (["DK5XYZ"], 0))

    def test_a_cleared_list_does_not_pair_with_the_next_recognition(self):
        s = self.state()
        s.recognise(Recognition(100, "DL1ABC"))
        s.clear("heard")
        self.assertIsNone(s.recognise(Recognition(102, "DJ0SH")))

    def test_heard_list_is_newest_first_and_capped(self):
        s = self.state()
        for i in range(20):
            s.recognise(Recognition(1000 + 60 * i, f"DL1A{chr(65 + i)}"))
        h = s.heard_list()
        self.assertEqual(len(h), 16)
        self.assertEqual(h[0].call, "DL1AT")
        self.assertEqual(len(bytes.fromhex(s.broadcast_frame())), 3 + 16 * 6)



class AppConfidence(unittest.TestCase):
    def test_the_apps_never_see_less_than_half(self):
        self.assertEqual([app_conf(x) for x in (0.31, 0.5, 0.726, 1.0)], [0.5, 0.5, 0.73, 1.0])
        self.assertEqual(app_conf(0.0), 0.0)                 # nothing known stays nothing known
