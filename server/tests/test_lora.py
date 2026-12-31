import unittest

from hambird_server import lora, protocol
from hambird_server.sx1262 import sync_bytes

S = lora.check({"station_call": "dk5xyz"})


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

    def test_station_call_sign(self):
        self.assertEqual(S["station_call"], "DK5XYZ")
        queue = [{"target": "DJ0SH", "source": "DO1YM", "left": 2}]
        self.assertEqual(lora.plan({**S, "station_call": ""}, 1000, queue, ["DL1ABC"], 360, True), [])     # no call sign: nothing is sent
        self.assertEqual(queue[0]["left"], 2)
        frames = lora.plan(S, 1000, queue, ["DL1ABC"], 360, True)
        self.assertEqual([k for k, _ in frames], ["beacon", "call", "broadcast", "ident"])           # it goes last
        self.assertEqual(protocol.describe(frames[-1][1]), {"kind": "ident", "text": "DK5XYZ", "sender": 1, "slot": 0, "call": "DK5XYZ"})
        self.assertEqual((frames[-1][1][0], len(frames[-1][1])), (0x60, 8))
        # short of airtime the call sign comes before a call: the least budget that allows a second frame
        budget = next(b / 100 for b in range(20, 100) if len(lora.plan(S, 1001, [dict(queue[0])], [], b / 100, True)) > 1)
        self.assertEqual([k for k, _ in lora.plan(S, 1001, [dict(queue[0])], [], budget, True)], ["beacon", "ident"])
        for bad in ("DK5 XYZ", "DK5XYZ/PORTABLE", 7):
            with self.assertRaises(ValueError):
                lora.check({"station_call": bad})
        for bad in (0, 11, 2.5):
            with self.assertRaises(ValueError):
                lora.check({"ident_min": bad})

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


class Unit(unittest.TestCase):
    """The transmitter unit over the link (module "remote")."""
    KEY = bytes(range(32))

    def envelope(self, n, msg, nonce="aa", key=None):
        import json
        from hambird_server import remote
        body = json.dumps(msg)
        return json.dumps({"n": n, "body": body, "mac": remote.mac(key or self.KEY, "u", nonce, n, body)})

    def test_envelope(self):
        import json
        from hambird_server import remote
        link = remote.Link(self.KEY, "aa")
        self.assertEqual(link.read(self.envelope(1, {"t": "hello", "id": "u1"}))["id"], "u1")
        for bad in (self.envelope(1, {"t": "status"}),                      # the counter did not grow
                    self.envelope(2, {"t": "status"}, nonce="bb"),          # another connection's nonce
                    self.envelope(2, {"t": "status"}, key=bytes(32)),       # another key
                    self.envelope(2, ["status"]), "{}", "x"):
            with self.assertRaises(ValueError):
                link.read(bad)
        self.assertEqual(link.read(self.envelope(5, {"t": "status"}))["t"], "status")
        out = json.loads(link.write({"t": "stop"}))
        self.assertEqual((out["n"], out["mac"]), (1, remote.mac(self.KEY, "s", "aa", 1, out["body"])))
        # what the server seals is not accepted as coming from the unit
        with self.assertRaises(ValueError):
            remote.Link(self.KEY, "aa").read(json.dumps(out))

    def test_reports_are_checked(self):
        from hambird_server import remote
        r = remote.status({"state": "bogus", "swr": "9", "fwd_w": 28.5, "temp_c": 900, "counts": {"beacon": 4, "call": -1},
                           "queue": [{"target": "DJ0SH", "source": "DO1YM", "left": 2}, 7]})
        self.assertEqual((r["state"], r["swr"], r["fwd_w"], r["temp_c"]), ("fault", None, 28.5, None))
        self.assertEqual(r["counts"], {"beacon": 4, "call": 0, "broadcast": 0, "ident": 0})
        self.assertEqual(r["queue"], [{"target": "DJ0SH", "source": "DO1YM", "left": 2}])
        self.assertIsNone(remote.frame({"ts": 1, "kind": "beacon", "hex": "zz"}))

    def test_remote_module(self):
        sent = []
        radio = lora.Lora()
        radio.forward = sent.append
        radio.configure({"enabled": True, "module": "remote", "pa_level": 1200, "power": 17})
        self.assertIsNone(radio.thread)
        self.assertEqual(radio.status["state"], "waiting")
        radio.heard = ["DL1ABC"]
        radio.unit_hello({"t": "hello", "id": "pico-1", "board": "Pico 2 W", "firmware": "0.1"})
        self.assertEqual(sent[0]["t"], "config")
        self.assertEqual((sent[0]["pa_level"], sent[0]["drive_dbm"], sent[0]["enabled"]), (1200, 17, True))
        self.assertEqual(sent[1], {"t": "heard", "calls": ["DL1ABC"]})
        radio.call("DJ0SH", "DO1YM")
        self.assertEqual(sent[2], {"t": "call", "target": "DJ0SH", "source": "DO1YM", "repeats": 3})
        self.assertEqual(radio.queue, [])
        radio.unit_status({"state": "ready", "fwd_w": 27.0, "rev_w": 0.4, "swr": 1.3, "temp_c": 41, "next": 120000,
                           "counts": {"beacon": 2}, "clock_synced": True})
        beacon = protocol.build_beacon(1, 0, 2, 0)
        radio.unit_frame({"ts": 120000, "kind": "beacon", "hex": beacon.hex(), "fwd_w": 28.0, "swr": 1.2})
        snap = radio.snapshot()
        self.assertEqual((snap["state"], snap["unit"]["id"], snap["unit"]["fwd_w"], snap["counts"]["beacon"]), ("ready", "pico-1", 28.0, 2))
        self.assertEqual((snap["frames"][0]["kind"], snap["frames"][0]["swr"], snap["clock_synced"]), ("beacon", 1.2, True))
        self.assertEqual((snap["next"], snap["frames"][0]["ts"]), (120.0, 120.0))
        radio.unit_status({"state": "fault", "fault": "swr"})
        self.assertEqual((radio.status["state"], radio.status["error"]), ("error", "swr"))
        radio.unit_gone()
        self.assertEqual((radio.status["state"], radio.unit), ("waiting", None))
        radio.configure({"enabled": True, "module": "remote", "transmit": False})
        self.assertEqual(radio.status["state"], "waiting")

    def test_firmware_for_the_unit(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from hambird_server import remote
        folder = Path(tempfile.mkdtemp())
        (folder / "bin").mkdir()
        data = b"\x00" * 3000 + b"HBUNIT-VERSION=0.3.0\x00" + b"\x01" * 500
        (folder / "bin" / "hambird-unit-pico2_w.bin").write_bytes(data)
        (folder / "bin" / "no-version.bin").write_bytes(b"\x00" * 100)
        found = remote.firmware(folder, "hambird-unit-pico2_w.bin")
        self.assertEqual(found, {"version": "0.3.0", "files": [
            {"path": "bin/hambird-unit-pico2_w.bin", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}]})
        for image in ("no-version.bin", "missing.bin", "../secret.bin", "x.txt", ""):
            self.assertIsNone(remote.firmware(folder, image))
        self.assertEqual(remote.hello({"id": "a", "image": "hambird-unit-pico2_w.bin"})["image"], "hambird-unit-pico2_w.bin")
        self.assertEqual(remote.hello({"id": "a", "image": "../../etc/passwd"})["image"], "")
        self.assertIsNotNone(remote.firmware_chunk(folder, {"path": "bin/hambird-unit-pico2_w.bin", "offset": 1024}))
        self.assertIsNone(remote.firmware_chunk(folder, {"path": "bin/../bin/hambird-unit-pico2_w.bin", "offset": 0}))
