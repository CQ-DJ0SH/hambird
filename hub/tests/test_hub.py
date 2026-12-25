import os
import tempfile
import unittest

os.environ["HAMBIRD_HUB_DB"] = os.path.join(tempfile.mkdtemp(), "hub.db")
os.environ["HAMBIRD_HUB_STATION_KEY"] = "test-key"
os.environ["HAMBIRD_HUB_CALLSIGNS"] = os.path.join(tempfile.mkdtemp(), "callsigns.txt")

LISTED = "DJ0SH\tJörg\nDL9OTH\tAnna\nDL1LIM\nDL2MAX\nDL3GONE\tUwe\ndl4list\tKai-Uwe\n"
with open(os.environ["HAMBIRD_HUB_CALLSIGNS"], "w", encoding="utf-8") as _f:
    _f.write(LISTED)

from fastapi.testclient import TestClient  # noqa: E402

from hambird_hub import app as hub  # noqa: E402
from hambird_hub.store import is_call  # noqa: E402

KEY = {"Authorization": "Bearer test-key"}


class HubTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = TestClient(hub.app)
        cls.c = cls.ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def setUp(self):
        hub.register_log.clear()

    def register(self, call):
        r = self.c.post("/api/register", json={"call": call})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["token"]

    def test_call_signs(self):
        for good in ("DJ0SH", "DB0SP", "DO1XYZ", "9A1AA", "W1AW", "F5ABC", "E73M"):
            self.assertTrue(is_call(good), good)
        for bad in ("", "DJ", "DJ0SH/P", "HELLO", "DJ0SH-9", "12345", "ABCDEFGHIJ"):
            self.assertFalse(is_call(bad), bad)

    def test_register_rejects_what_is_not_a_call_sign(self):
        self.assertEqual(self.c.post("/api/register", json={"call": "hello world"}).status_code, 400)
        self.assertEqual(self.c.post("/api/register", json={"call": "X" * 50}).status_code, 422)

    def test_register_is_limited_per_address(self):
        for _ in range(hub.REGISTER_PER_HOUR):
            self.register("DL1LIM")[:0]
            hub.store.db.execute("DELETE FROM devices WHERE call='DL1LIM'")
        self.assertEqual(self.c.post("/api/register", json={"call": "DL1LIM"}).status_code, 429)

    def test_devices_per_call_sign_are_limited(self):
        for _ in range(5):
            self.register("DL2MAX")
        self.assertEqual(self.c.post("/api/register", json={"call": "DL2MAX"}).status_code, 409)

    def test_station_needs_the_key(self):
        for headers in ({}, {"Authorization": "Bearer wrong"}):
            with self.assertRaises(Exception):
                with self.c.websocket_connect("/ws/station", headers=headers) as ws:
                    ws.receive_json()

    def test_app_with_unknown_token_is_turned_away(self):
        with self.c.websocket_connect("/ws/app") as ws:
            ws.send_json({"token": "nope"})
            self.assertEqual(ws.receive_json(), {"t": "unknown"})

    def test_call_reaches_only_the_app_of_the_target(self):
        mine, other = self.register("DJ0SH"), self.register("DL9OTH")
        before = self.c.get("/api/status").json()
        self.assertFalse(before["online"])
        with self.c.websocket_connect("/ws/station", headers=KEY) as st:
            subs = st.receive_json()
            self.assertEqual(subs["t"], "subscribers")
            self.assertIn("DJ0SH", subs["calls"])
            with self.c.websocket_connect("/ws/app") as a, self.c.websocket_connect("/ws/app") as b:
                a.send_json({"token": mine})
                b.send_json({"token": other})
                hello = a.receive_json()
                self.assertEqual((hello["t"], hello["call"], hello["online"], hello["listening"]), ("hello", "DJ0SH", True, False))
                b.receive_json()
                st.send_json({"t": "status", "connected": True, "asr_enabled": True, "asr_ready": True, "repeater": "db0sp", "frequency": "439.300"})
                self.assertEqual(a.receive_json(), {"t": "status", "online": True, "listening": True, "repeater": "DB0SP", "frequency": "439.300"})
                self.assertEqual(self.c.get("/api/status").json()["repeater"], "DB0SP")
                self.assertEqual(b.receive_json()["listening"], True)
                st.send_text("not json")                       # skipped, the link stays
                st.send_json({"t": "heard", "list": [{"call": "DL1ABC", "last": 5.0}, {"call": "DJ0SH", "last": 4.0}]})
                self.assertEqual(a.receive_json()["heard"][0], {"call": "DL1ABC", "last": 5.0, "conf": 0.0})
                b.receive_json()
                st.send_json({"t": "call", "ts": 6.0, "target": "DJ0SH", "source": "DL1ABC", "source_name": "Anna", "conf": 0.87})
                self.assertEqual(a.receive_json(), {"t": "call", "ts": 6.0, "target": "DJ0SH", "source": "DL1ABC", "source_name": "Anna", "conf": 0.87})
                st.send_json({"t": "call", "ts": 7.0, "target": "DJ0SH", "source": "TEST", "source_name": "Dashboard", "test": True})
                self.assertEqual(a.receive_json(), {"t": "call", "ts": 7.0, "target": "DJ0SH", "source": "TEST",
                                                    "source_name": "Dashboard", "conf": 0.0, "test": True})   # delivered, not counted below
                st.send_json({"t": "status", "connected": False})
                self.assertEqual(b.receive_json(), {"t": "status", "online": True, "listening": False, "repeater": "", "frequency": ""})   # b never saw the call
            status = self.c.get("/api/status").json()
            self.assertTrue(status["online"])
            self.assertEqual(status["calls"], before["calls"] + 1)
            self.assertEqual(status["heard"], before["heard"] + 2)
            self.assertNotIn("DJ0SH", str(status))
        self.assertFalse(self.c.get("/api/status").json()["online"])
        # A later connection is told about the call it missed
        with self.c.websocket_connect("/ws/app") as a:
            a.send_json({"token": mine})
            self.assertEqual((lambda c: (c["source"], c["conf"]))(a.receive_json()["calls"][0]), ("DL1ABC", 0.87))

    def test_only_call_signs_of_the_register_and_the_first_name_comes_back(self):
        self.assertEqual(self.c.post("/api/register", json={"call": "DL5NOPE"}).status_code, 403)
        r = self.c.post("/api/register", json={"call": "dl4list"})
        self.assertEqual((r.status_code, r.json()["call"], r.json()["name"]), (201, "DL4LIST", "Kai-Uwe"))
        with self.c.websocket_connect("/ws/app") as ws:
            ws.send_json({"token": r.json()["token"]})
            self.assertEqual(ws.receive_json()["name"], "Kai-Uwe")
        path = os.environ["HAMBIRD_HUB_CALLSIGNS"]
        try:
            with open(path, "w", encoding="utf-8") as f:      # the call sign was given back
                f.write("DJ0SH\tJörg\n")
            os.utime(path, (1, 1))
            with self.c.websocket_connect("/ws/app") as ws:
                ws.send_json({"token": r.json()["token"]})
                self.assertEqual(ws.receive_json(), {"t": "unknown"})
            self.assertNotIn("DL4LIST", hub.store.subscribers())
            os.remove(path)
            self.assertEqual(self.c.post("/api/register", json={"call": "DJ0SH"}).status_code, 503)   # no list: nobody
        finally:
            with open(path, "w", encoding="utf-8") as f:
                f.write(LISTED)

    def test_root_sends_people_to_the_website(self):
        r = self.c.get("/", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (302, "https://hambird.de/"))

    def test_unregister(self):
        token = self.register("DL3GONE")
        self.assertTrue(self.c.post("/api/unregister", json={"token": token}).json()["removed"])
        self.assertFalse(self.c.post("/api/unregister", json={"token": token}).json()["removed"])
        self.assertNotIn("DL3GONE", hub.store.subscribers())


if __name__ == "__main__":
    unittest.main()
