"""Run with Python on a desk:  python3 -m unittest discover -s tests   (from the transmitter folder)"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from hambird import link, protocol, unit          # noqa: E402
from hambird.sim import Board                      # noqa: E402
from hambird.sx126x import SX126x                  # noqa: E402

KEY = bytes(range(32))


def make(**settings):
    u = unit.Unit(Board(real_time=False), "ws://x/ws", KEY, "t1", data_dir=tempfile.mkdtemp() + "/")
    u.handle({"t": "config", "enabled": True, **settings})
    u.board.radio.begin(434900000, 9, 125000, 5, 8, 0x2B, 17)
    u.radio_ok = True
    return u


class Protocol(unittest.TestCase):
    def test_frames_as_the_server_builds_them(self):
        self.assertEqual(protocol.build_beacon(3, 5, 29000000, 3).hex(), "103501ba814003")
        self.assertEqual(len(protocol.build_call(1, 0, "DJ0SH", "DK0ABC/P")), 14)
        self.assertEqual(protocol.build_broadcast(1, 0, ["DL1ABC"] * 20)[2], 16)

    def test_airtime(self):
        # hambird.de: beacon about 0.12 s, call about 0.17 s
        self.assertAlmostEqual(protocol.airtime_ms(7), 124, delta=2)
        self.assertAlmostEqual(protocol.airtime_ms(14), 165, delta=2)
        self.assertAlmostEqual(protocol.airtime_ms(14, 12, 125000, 5, 8), 1155, delta=3)


class Link(unittest.TestCase):
    def test_hmac(self):
        import hashlib
        import hmac
        for key in (b"k", KEY, bytes(100)):
            self.assertEqual(link.hmac_sha256(key, b"data"), hmac.new(key, b"data", hashlib.sha256).digest())

    def test_envelope(self):
        seal = link.Seal(KEY, "aa")
        out = json.loads(seal.write({"t": "hello"}))
        self.assertEqual(out["mac"], link.mac(KEY, "u", "aa", 1, out["body"]))
        body = json.dumps({"t": "stop"})
        good = json.dumps({"n": 1, "body": body, "mac": link.mac(KEY, "s", "aa", 1, body)})
        self.assertEqual(seal.read(good), {"t": "stop"})
        for bad in (good,                                                             # the same counter again
                    json.dumps({"n": 2, "body": body, "mac": link.mac(KEY, "u", "aa", 2, body)}),   # the unit's own direction
                    json.dumps({"n": 2, "body": body, "mac": link.mac(KEY, "s", "bb", 2, body)}), "{}"):
            with self.assertRaises(ValueError):
                seal.read(bad)

    def test_url(self):
        self.assertEqual(link.split_url("ws://10.0.0.2:8460/ws/transmitter"), ("10.0.0.2", 8460, "/ws/transmitter"))
        with self.assertRaises(ValueError):
            link.split_url("wss://x/")


class Logic(unittest.TestCase):
    def test_plan(self):
        s = unit.check({"broadcast_min": 10})
        queue = [{"target": "DJ0SH", "source": "DO1YM", "left": 2}]
        kinds = [k for k, f in unit.plan(s, 20, queue, ["DL1ABC"], 60000)]
        self.assertEqual(kinds, ["beacon", "call", "broadcast"])
        self.assertEqual(queue[0]["left"], 1)
        self.assertEqual(unit.plan(s, 21, [], [], 100), [])                       # no airtime left: not even the beacon
        self.assertEqual(unit.plan(unit.check({"beacon": False}), 20, queue, [], 60000), [])

    def test_settings_are_checked(self):
        u = make(pa_level=1500)
        with self.assertRaises(ValueError):
            u.handle({"t": "config", "pa_level": 5000})
        with self.assertRaises(ValueError):
            u.handle({"t": "config", "frequency": "434900000"})
        self.assertEqual(u.s["pa_level"], 1500)
        with open(u.file) as f:
            self.assertEqual(json.load(f)["pa_level"], 1500)                      # kept for the next start

    def test_swr(self):
        self.assertIsNone(unit.swr_of(0.1, 0.05))
        self.assertAlmostEqual(unit.swr_of(25.0, 1.0), 1.5, places=2)
        self.assertEqual(unit.swr_of(10.0, 12.0), 99.0)

    def test_frame_keys_the_amplifier_only_while_it_goes_out(self):
        u = make(pa_level=3200)
        start, fwd, rev = u.send_frame("beacon", protocol.build_beacon(1, 0, 5, 0))
        self.assertEqual(u.board.radio.frames[-1][1], 3200)
        self.assertEqual((u.board.level, u.board.leds["tx"]), (0, 0))
        self.assertAlmostEqual(fwd, 30.1, places=1)
        u.reduced = True
        u.send_frame("beacon", protocol.build_beacon(1, 0, 6, 0))
        self.assertEqual(u.board.radio.frames[-1][1], 1600)

    def test_guards(self):
        u = make()
        self.assertTrue(u.guard())
        u.board.temp = 75
        self.assertFalse(u.guard())
        self.assertEqual(u.fault, "temperature")
        u.board.temp = 65                                                         # not yet 10 degrees below
        self.assertFalse(u.guard())
        u.board.temp = 55
        self.assertTrue(u.guard())
        u.board.clock = False
        self.assertFalse(u.guard())
        self.assertEqual((u.fault, u.state()), ("clock", "fault"))
        u.board.clock = True
        u.queue.append({"target": "A", "source": "B", "left": 1})
        u.board.offset = 301000                                                   # five minutes without the server
        self.assertFalse(u.guard())
        self.assertEqual((u.fault, u.queue), ("contact", []))
        u.last_contact = u.board.mono_ms()
        self.assertTrue(u.guard())
        u.fault = "swr"
        self.assertFalse(u.guard())                                               # stays until the server's config
        u.handle({"t": "config", "enabled": True})
        self.assertTrue(u.guard())
        u.handle({"t": "stop"})
        self.assertFalse(u.guard())
        self.assertEqual(u.state(), "off")

    def test_calls_and_heard(self):
        u = make()
        u.handle({"t": "call", "target": "dj0sh", "source": "DO1YM", "repeats": 2})
        u.handle({"t": "call", "target": "not a call!", "source": "DO1YM"})
        u.handle({"t": "heard", "calls": ["DL1ABC", 7 and "x y", "DB0SP"]})
        self.assertEqual(u.queue, [{"target": "DJ0SH", "source": "DO1YM", "left": 2}])
        self.assertEqual(u.heard, ["DL1ABC", "DB0SP"])


class Chip(unittest.TestCase):
    def test_set_up(self):
        sent = []

        def cmd(data):
            sent.append(bytes(data))
            return bytes([0, 0x22]) + bytes(len(data))                            # status: standby
        chip = SX126x(cmd, lambda: None, lambda tx, rx: None)
        chip.begin(434900000, 9, 125000, 5, 8, 0x2B, 17)
        self.assertIn(bytes([0x86]) + (434900000 * 33554432 // 32000000).to_bytes(4, "big"), sent)
        self.assertIn(bytes([0x8B, 9, 0x04, 1, 0]), sent)
        self.assertIn(bytes([0x0D, 0x07, 0x40, 0x24, 0xB4]), sent)                # network ID 2B as sync 24 B4
        self.assertIn(bytes([0x97, 2, 0, 1, 0x40]), sent)                         # TCXO 1.8 V
        self.assertIn(bytes([0x98, 0x6B, 0x6F]), sent)                            # image calibration 430 to 440 MHz


if __name__ == "__main__":
    unittest.main()
