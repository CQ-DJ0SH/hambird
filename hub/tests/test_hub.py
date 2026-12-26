import base64
import json
import os
import queue
import threading
import tempfile
import time
import unittest

os.environ["HAMBIRD_HUB_DB"] = os.path.join(tempfile.mkdtemp(), "hub.db")
os.environ["HAMBIRD_HUB_STATION_KEY"] = "test-key"
os.environ["HAMBIRD_HUB_REVIEW_CALL"] = "DL0REV"       # stands for the call sign a hub sets for a review

# what the station's register holds; the hub has none and asks the station
LISTED = {"DJ0SH": "Jörg", "DL9OTH": "Anna", "DL1LIM": "", "DL2MAX": "", "DL3GONE": "Uwe", "DL4LIST": "Kai-Uwe"}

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

    def post_register(self, call, answer=lambda call: {"known": call in LISTED, "name": LISTED.get(call, "")}):
        """Registers while a station is connected that answers the hub's question about the call sign."""
        return self.post_asking("/api/register", {"call": call}, answer)

    def post_asking(self, path, body, answer=lambda call: {"known": call in LISTED, "name": LISTED.get(call, "")}):
        """A request for which the hub asks the station about a call sign; the test plays the station."""
        got = []
        with self.c.websocket_connect("/ws/station", headers=KEY) as st:
            st.receive_json()
            asking = threading.Thread(target=lambda: got.append(self.c.post(path, json=body)))
            asking.start()
            while asking.is_alive():
                if got:
                    break
                try:
                    m = self.inbox(st)
                except queue.Empty:
                    continue
                if m.get("t") == "lookup" and answer:
                    st.send_json({"t": "lookup", "id": m["id"], **answer(m["call"])})
            asking.join()
        return got[0]

    def next_of(self, ws, kind, wait=2.0):
        """The next message of one kind on a test socket; others (the reports on the apps) are skipped."""
        end = time.time() + wait
        while time.time() < end:
            try:
                m = self.inbox(ws)
            except queue.Empty:
                continue
            if m.get("t") == kind:
                return m
        self.fail("no " + kind)

    def inbox(self, ws, wait=0.05):
        """The next message on a test socket, or queue.Empty: receive_json alone would block for good."""
        if not hasattr(ws, "box"):
            ws.box = queue.Queue()

            def read():
                try:
                    while True:
                        ws.box.put(ws.receive_json())
                except Exception:  # noqa: BLE001 - socket closed
                    pass
            threading.Thread(target=read, daemon=True).start()
        return ws.box.get(timeout=wait)

    def register(self, call):
        r = self.post_register(call)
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
        self.assertEqual(self.post_register("DL1LIM").status_code, 429)

    def test_devices_per_call_sign_are_limited(self):
        for _ in range(5):
            self.register("DL2MAX")
        self.assertEqual(self.post_register("DL2MAX").status_code, 409)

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
                st.send_json({"t": "heard", "list": [{"call": "DL1ABC", "last": 5.0, "cls": "E"}, {"call": "DJ0SH", "last": 4.0, "cls": "X"}]})
                heard = a.receive_json()["heard"]
                self.assertEqual({k: heard[0][k] for k in ("call", "last", "conf", "cls")}, {"call": "DL1ABC", "last": 5.0, "conf": 0.0, "cls": "E"})
                self.assertEqual(heard[0]["name"], "")          # the hub has no register: no name without the station's
                self.assertEqual(heard[1]["cls"], "")           # only the classes there are
                b.receive_json()
                # the name the station sends is passed on, tidied
                st.send_json({"t": "heard", "list": [{"call": "DL1ABC", "last": 5.0, "cls": "E", "name": "Anna  Full\tName"}]})
                self.assertEqual(a.receive_json()["heard"][0]["name"], "Anna Full Name")
                b.receive_json()
                st.send_json({"t": "call", "ts": 6.0, "target": "DJ0SH", "source": "DL1ABC", "conf": 0.87, "cls": "A"})
                self.assertEqual(a.receive_json(), {"t": "call", "ts": 6.0, "target": "DJ0SH", "source": "DL1ABC",
                                                    "source_name": "", "conf": 0.87, "cls": "A"})
                st.send_json({"t": "call", "ts": 6.5, "target": "DJ0SH", "source": "DL1ABC", "source_name": "Anna Full Name", "conf": 0.87, "cls": "A"})
                self.assertEqual(a.receive_json()["source_name"], "Anna Full Name")
                st.send_json({"t": "call", "ts": 7.0, "target": "DJ0SH", "source": "TEST", "source_name": "Dashboard", "test": True})
                self.assertEqual(a.receive_json(), {"t": "call", "ts": 7.0, "target": "DJ0SH", "source": "TEST",
                                                    "source_name": "Dashboard", "conf": 0.0, "cls": "", "test": True})   # delivered, not counted below
                st.send_json({"t": "status", "connected": False})
                self.assertEqual(b.receive_json(), {"t": "status", "online": True, "listening": False, "repeater": "", "frequency": ""})   # b never saw the call
            status = self.c.get("/api/status").json()
            self.assertTrue(status["online"])
            self.assertEqual(status["calls"], before["calls"] + 2)
            self.assertEqual(status["heard"], before["heard"] + 2)
            self.assertNotIn("DJ0SH", str(status))
        self.assertFalse(self.c.get("/api/status").json()["online"])
        # A later connection is told about the call it missed
        with self.c.websocket_connect("/ws/app") as a:
            a.send_json({"token": mine})
            self.assertEqual((lambda c: (c["source"], c["conf"]))(a.receive_json()["calls"][0]), ("DL1ABC", 0.87))

    def test_the_station_says_which_call_signs_exist_and_gives_the_name(self):
        self.assertEqual(self.post_register("DL5NOPE").status_code, 403)
        r = self.post_register("dl4list")
        self.assertEqual((r.status_code, r.json()["call"], r.json()["name"]), (201, "DL4LIST", "Kai-Uwe"))
        with self.c.websocket_connect("/ws/app") as ws:          # the name is kept for a registered call sign
            ws.send_json({"token": r.json()["token"]})
            self.assertEqual(ws.receive_json()["name"], "Kai-Uwe")
        with self.c.websocket_connect("/ws/station", headers=KEY) as st:     # the station may change it
            st.receive_json()
            st.send_json({"t": "names", "names": {"DL4LIST": "Kai-Uwe Example", "DL5NOPE": "Nobody"}})
            st.send_json({"t": "status"})
            self.wait_for(lambda: hub.store.name("DL4LIST") == "Kai-Uwe Example")
            self.assertEqual(hub.store.name("DL5NOPE"), "")       # only for registered call signs
        # no station, a station without a register, or one that does not answer: nobody can register
        self.assertEqual(self.c.post("/api/register", json={"call": "DJ0SH"}).status_code, 503)
        self.assertEqual(self.post_register("DJ0SH", answer=lambda call: {}).status_code, 503)
        real, hub.LOOKUP_S = hub.LOOKUP_S, 0.2
        try:
            self.assertEqual(self.post_register("DJ0SH", answer=None).status_code, 503)
        finally:
            hub.LOOKUP_S = real
        self.c.post("/api/unregister", json={"token": r.json()["token"]})
        self.assertEqual(hub.store.name("DL4LIST"), "")           # gone with the registration

    def wait_for(self, done):
        for _ in range(100):
            if done():
                return
            time.sleep(0.02)
        self.fail("nothing happened")

    def test_a_registered_app_can_ask_for_the_name_of_a_call_sign(self):
        token = self.register("DJ0SH")
        r = self.post_asking("/api/name", {"token": token, "call": "dl9oth"})
        self.assertEqual((r.status_code, r.json()), (200, {"call": "DL9OTH", "known": True, "name": "Anna"}))
        r = self.post_asking("/api/name", {"token": token, "call": "DL5NONE"})
        self.assertEqual(r.json(), {"call": "DL5NONE", "known": False, "name": ""})
        self.assertIsNone(hub.store.name("DL9OTH") or None)                       # asked for, not kept
        self.assertEqual(self.c.post("/api/name", json={"token": "x" * 20, "call": "DL9OTH"}).status_code, 404)
        self.assertEqual(self.c.post("/api/name", json={"token": token, "call": "not a call"}).status_code, 400)
        self.assertEqual(self.c.post("/api/name", json={"token": token, "call": "DL9OTH"}).status_code, 503)   # no station
        hub.name_log["DJ0SH"].extend([time.time()] * hub.NAMES_PER_HOUR)
        self.assertEqual(self.c.post("/api/name", json={"token": token, "call": "DL9OTH"}).status_code, 429)
        hub.name_log.clear()

    def test_push_reaches_an_iphone_whose_app_is_not_connected(self):
        token = self.register("DL4LIST")
        apns, sent, answer = "ab" * 32, [], [True]

        async def fake(address, sandbox, test=False):
            sent.append((address, sandbox, test))
            return answer[0]

        real, hub.push.send = hub.push.send, fake
        try:
            self.assertEqual(self.c.post("/api/push", json={"token": "nope", "apns": apns}).status_code, 404)
            self.assertEqual(self.c.post("/api/push", json={"token": token, "apns": "not hex"}).status_code, 422)
            r = self.c.post("/api/push", json={"token": token, "apns": apns, "sandbox": True})
            self.assertEqual(r.json(), {"push": False})          # stored; this hub has no key from Apple
            with self.c.websocket_connect("/ws/station", headers=KEY) as st:
                st.receive_json()
                call = {"t": "call", "ts": 8.0, "target": "DL4LIST", "source": "DL1ABC"}
                st.send_json(call)
                self.wait_for(lambda: sent)
                self.assertEqual(sent, [(apns, True, False)])
                with self.c.websocket_connect("/ws/app") as a:       # connected: the app has the call already
                    a.send_json({"token": token})
                    a.receive_json()
                    st.send_json({**call, "ts": 9.0})
                    a.receive_json()
                    st.send_json({"t": "status"})
                    a.receive_json()
                self.assertEqual(len(sent), 1)
                self.wait_for(lambda: not hub.connected)
                answer[0] = False                                  # Apple no longer knows the address: forgotten
                st.send_json({**call, "ts": 10.0, "test": True})
                self.wait_for(lambda: len(sent) == 2)
                self.assertEqual(sent[1], (apns, True, True))
                self.wait_for(lambda: not hub.store.push_targets("DL4LIST"))
                self.c.post("/api/push", json={"token": token, "apns": apns})
                self.assertEqual(len(hub.store.push_targets("DL4LIST")), 1)
                self.c.post("/api/push", json={"token": token, "apns": ""})      # switched off in the app
                self.assertEqual(hub.store.push_targets("DL4LIST"), [])
                self.c.post("/api/push", json={"token": token, "apns": apns})
                self.c.post("/api/unregister", json={"token": token})
                self.assertEqual(hub.store.db.execute("SELECT COUNT(*) FROM push").fetchone()[0], 0)
        finally:
            hub.push.send = real

    def test_push_carries_no_call_sign_and_is_signed_for_apple(self):
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

        self.assertEqual(hub.push.payload(False)["aps"]["alert"], {"title-loc-key": "push_title", "loc-key": "push_call"})
        self.assertEqual(hub.push.payload(True)["aps"]["alert"]["loc-key"], "push_test")
        key = ec.generate_private_key(ec.SECP256R1())
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        head, body, sig = hub.push.provider_token(pem, "KEYID12345", "TEAM123456", 1000.0).split(".")
        pad = lambda t: base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))  # noqa: E731
        self.assertEqual(json.loads(pad(head)), {"alg": "ES256", "kid": "KEYID12345"})
        self.assertEqual(json.loads(pad(body)), {"iss": "TEAM123456", "iat": 1000})
        raw = pad(sig)
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        key.public_key().verify(der, f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256()))      # raises if wrong

    def test_root_sends_people_to_the_website(self):
        r = self.c.get("/", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (302, "https://hambird.de/"))

    def test_the_station_can_delete_a_registration(self):
        token, other = self.register("DL3GONE"), self.register("DL9OTH")
        with self.c.websocket_connect("/ws/station", headers=KEY) as st:
            st.receive_json()
            with self.c.websocket_connect("/ws/app") as a:
                a.send_json({"token": token})
                a.receive_json()
                st.send_json({"t": "call", "ts": 20.0, "target": "DL3GONE", "source": "DL1ABC"})
                a.receive_json()
                st.send_json({"t": "unregister", "call": "dl3gone"})
                self.assertEqual(a.receive_json(), {"t": "unknown"})       # the app is told and has to register again
            subs = self.next_of(st, "subscribers")
            self.assertNotIn("DL3GONE", subs["calls"])
            self.assertIn("DL9OTH", subs["calls"])                         # nobody else is touched
        self.assertEqual((hub.store.name("DL3GONE"), hub.store.calls_for("DL3GONE")), ("", []))
        with self.c.websocket_connect("/ws/app") as a:
            a.send_json({"token": token})
            self.assertEqual(a.receive_json(), {"t": "unknown"})
        self.c.post("/api/unregister", json={"token": other})

    def test_the_station_learns_which_apps_can_be_reached(self):
        token = self.register("DL9OTH")
        real, hub.push.enabled = hub.push.enabled, lambda: True
        try:
            with self.c.websocket_connect("/ws/station", headers=KEY) as st:
                self.assertEqual(self.next_of(st, "presence")["apps"]["DL9OTH"], "offline")
                with self.c.websocket_connect("/ws/app") as a:
                    a.send_json({"token": token})
                    a.receive_json()
                    self.assertEqual(self.next_of(st, "presence")["apps"]["DL9OTH"], "online")
                gone = self.next_of(st, "presence")
                self.assertEqual(gone["apps"]["DL9OTH"], "offline")
                self.assertAlmostEqual(gone["seen"]["DL9OTH"], time.time(), delta=5)      # last connected: just now
                self.c.post("/api/push", json={"token": token, "apns": "cd" * 32})      # an iPhone: Apple can wake it
                self.assertEqual(self.next_of(st, "presence")["apps"]["DL9OTH"], "push")
                self.c.post("/api/unregister", json={"token": token})
                self.assertNotEqual(self.next_of(st, "presence")["apps"].get("DL9OTH"), "push")   # gone with the device
        finally:
            hub.push.enabled = real

    def test_unregister(self):
        token = self.register("DL3GONE")
        self.assertTrue(self.c.post("/api/unregister", json={"token": token}).json()["removed"])
        self.assertFalse(self.c.post("/api/unregister", json={"token": token}).json()["removed"])
        self.assertNotIn("DL3GONE", hub.store.subscribers())

    def test_the_review_call_sign_gets_made_up_data_and_stays_apart(self):
        before = self.c.get("/api/status").json()["registered"]
        # no station is connected: the register is not asked
        r = self.c.post("/api/register", json={"call": "dl0rev"})
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual((body["call"], body["name"], body["repeater"]), ("DL0REV", "Review", "DEMO"))
        token = body["token"]
        self.assertEqual(self.c.post("/api/register", json={"call": "DL0REV"}).json()["token"], token)
        self.assertEqual(self.c.get("/api/status").json()["registered"], before)      # not stored, not counted
        self.assertNotIn("DL0REV", hub.store.subscribers())
        with self.c.websocket_connect("/ws/app") as ws:
            ws.send_text(json.dumps({"token": token}))
            hello = ws.receive_json()
            self.assertEqual((hello["t"], hello["call"], hello["listening"]), ("hello", "DL0REV", True))
            self.assertGreaterEqual(len(hello["calls"]), 3)
            self.assertTrue(all(c["target"] == "DL0REV" and c["ts"] <= time.time() for c in hello["calls"]))
            self.assertEqual([h["call"] for h in hello["heard"]][:2], ["DO7MNO", "DG3TUV"])
            again = hub.demo.hello(time.time() + 5)         # connecting again brings the same entries
            self.assertEqual(again["calls"], hello["calls"])
            self.assertNotIn("DL0REV", hub.apps)           # nothing the station says reaches it
            self.assertNotIn("DL0REV", hub.presence())
        # names come from the made-up stations, never from the register
        self.assertEqual(self.c.post("/api/name", json={"token": token, "call": "DO7MNO"}).json(),
                         {"call": "DO7MNO", "known": True, "name": "Dora"})
        self.assertEqual(self.c.post("/api/name", json={"token": token, "call": "DJ0SH"}).json()["known"], False)
        self.assertEqual(self.c.post("/api/push", json={"token": token, "apns": "ab" * 32}).json(), {"push": False})
        self.assertEqual(self.c.post("/api/unregister", json={"token": token}).json(), {"removed": True})



if __name__ == "__main__":
    unittest.main()
