import unittest

from hambird_server import lora, protocol
from hambird_server.sx1262 import sync_bytes

S = lora.check({})


class Frames(unittest.TestCase):
    def test_airtime_as_on_the_site(self):
        # hambird.de: beacon about 0.12 s, call about 0.17 s, broadcast with 16 call signs about 0.53 s
        self.assertAlmostEqual(protocol.airtime(7), 0.1239, places=3)
        self.assertAlmostEqual(protocol.airtime(14), 0.165, places=2)
        self.assertAlmostEqual(protocol.airtime(3 + 96), 0.554, places=2)

    def test_airtime_with_long_symbols(self):
        # SF12 at 125 kHz: 32.8 ms a symbol, sent with low data rate optimisation
        self.assertAlmostEqual(protocol.airtime(14, 12, 125000, 5, 8), 1.155, places=2)

    def test_beacon(self):
        frame = protocol.build_beacon(3, 5, 29_000_000, 3)
        self.assertEqual(frame.hex(), "10" + "35" + "01ba8140" + "03")
        self.assertEqual(protocol.describe(frame), {"kind": "beacon", "sender": 3, "slot": 5,
                                                    "text": "minute 29000000, then: call, broadcast",
                                                    "minute": 29000000, "announce": ["call", "broadcast"]})

    def test_describe(self):
        self.assertEqual(protocol.describe(protocol.build_call(1, 0, "DJ0SH", "DK0ABC/P"))["text"], "DJ0SH from DK0ABC/P")
        self.assertEqual(protocol.describe(protocol.build_broadcast(1, 0, ["DL1ABC", "DB0SP"]))["text"], "DL1ABC DB0SP")
        for junk in (b"", b"\x10", b"\x11\x00", b"\xf0\x00\x00", protocol.build_call(1, 0, "A", "B")[:-1]):
            self.assertEqual(protocol.describe(junk)["kind"], "unknown")

    def test_sync_word(self):
        # one byte on the air, two in the chip: as RadioLib maps it, so the firmware hears this transmitter
        self.assertEqual(sync_bytes(0x12), (0x14, 0x24))
        self.assertEqual(sync_bytes(0x2B), (0x24, 0xB4))


class Plan(unittest.TestCase):
    def test_beacon_alone(self):
        frames = lora.plan(S, 1001, [], [], 360)
        self.assertEqual(frames, [("beacon", protocol.build_beacon(1, 0, 1001, 0))])

    def test_call_is_announced_and_repeated(self):
        queue = [{"target": "DJ0SH", "source": "DO1YM", "left": 2}]
        first = lora.plan(S, 1001, queue, [], 360)
        self.assertEqual([k for k, _ in first], ["beacon", "call"])
        self.assertEqual(first[0][1][-1], protocol.ANNOUNCE_CALL)
        self.assertEqual(queue[0]["left"], 1)
        lora.plan(S, 1002, queue, [], 360)
        self.assertEqual(queue, [])
        self.assertEqual([k for k, _ in lora.plan(S, 1003, queue, [], 360)], ["beacon"])

    def test_broadcast_when_due(self):
        self.assertEqual([k for k, _ in lora.plan(S, 1000, [], ["DL1ABC"], 360)], ["beacon", "broadcast"])
        self.assertEqual([k for k, _ in lora.plan(S, 1001, [], ["DL1ABC"], 360)], ["beacon"])
        self.assertEqual([k for k, _ in lora.plan(S, 1000, [], [], 360)], ["beacon"])
        self.assertEqual([k for k, _ in lora.plan({**S, "broadcast_min": 0}, 1000, [], ["DL1ABC"], 360)], ["beacon"])

    def test_sender_and_slot_in_every_frame(self):
        s = {**S, "sender": 7, "slot": 9}
        for _, frame in lora.plan(s, 1000, [{"target": "A", "source": "B", "left": 1}], ["C"], 360):
            self.assertEqual(frame[1], 0x79)

    def test_everything_fits_the_slot(self):
        queue = [{"target": "DJ0SH", "source": f"DL{i % 10}AB{chr(65 + i // 10)}", "left": 3} for i in range(30)]
        frames = lora.plan(S, 1000, queue, ["DL1ABC"] * 16, 360)
        on_air = sum(lora.airtime(S, len(f)) + lora.GAP_S for _, f in frames)
        self.assertLess(on_air, protocol.SLOT_S)
        self.assertTrue(any(q["left"] == 3 for q in queue))          # the rest waits for the next minute

    def test_duty_limit(self):
        queue = [{"target": "DJ0SH", "source": "DO1YM", "left": 2}]
        self.assertEqual([k for k, _ in lora.plan(S, 1001, queue, [], 0.2)], ["beacon"])     # room for the beacon only
        self.assertEqual(queue[0]["left"], 2)
        self.assertEqual(lora.plan(S, 1001, queue, [], 0.05), [])

    def test_no_beacon_no_frames(self):
        queue = [{"target": "DJ0SH", "source": "DO1YM", "left": 2}]
        self.assertEqual(lora.plan({**S, "beacon": False}, 1000, queue, ["DL1ABC"], 360), [])
        self.assertEqual(queue[0]["left"], 2)


class Settings(unittest.TestCase):
    def test_defaults_follow_the_protocol(self):
        self.assertEqual((S["sf"], S["bw"], S["cr"], S["preamble"], S["net_id"]), (9, 125000, 5, 8, 0x2B))
        self.assertFalse(S["enabled"])

    def test_rejects(self):
        for bad in ({"sf": 13}, {"bw": 100000}, {"frequency": 100}, {"power": 23}, {"sender": 16}, {"slot": -1},
                    {"enabled": "yes"}, {"sf": 9.5}, {"cs": 99}, {"gpio_chip": "/etc/passwd"}, {"duty_limit": 0},
                    {"net_id": 256}, {"sf": True}):
            with self.assertRaises(ValueError, msg=str(bad)):
                lora.check(bad)

    def test_unknown_keys_are_dropped(self):
        self.assertNotIn("nonsense", lora.check({"nonsense": 1}))


class Transmitter(unittest.TestCase):
    def test_off_by_default_and_snapshot(self):
        t = lora.Lora(driver=lora.Fake)
        t.configure({})
        snap = t.snapshot()
        self.assertEqual(snap["state"], "off")
        self.assertEqual(snap["sync"], "24b4")
        self.assertEqual(snap["airtimes"]["symbol_ms"], 4.096)

    def test_queue(self):
        t = lora.Lora(driver=lora.Fake)
        t.call("DJ0SH", "DO1YM")
        t.call("DJ0SH", "TEST", 1)
        self.assertEqual([q["left"] for q in t.snapshot()["queue"]], [3, 1])


if __name__ == "__main__":
    unittest.main()
