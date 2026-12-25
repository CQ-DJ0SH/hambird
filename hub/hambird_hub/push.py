"""Push notifications for iPhones through Apple (APNs).

iOS does not let an app keep a connection in the background, so the hub asks Apple to wake the
iPhone. The notification always carries the same text and no call sign: Apple learns that and
when an iPhone was notified, not who called whom. The app then fetches the call itself.

Settings (environment); without the first three no push is sent:
  HAMBIRD_HUB_APNS_KEY      path of the key file from the Apple developer account (AuthKey_XXXX.p8)
  HAMBIRD_HUB_APNS_KEY_ID   the ten characters Apple shows for that key
  HAMBIRD_HUB_APNS_TEAM_ID  the team of the developer account
  HAMBIRD_HUB_APNS_TOPIC    bundle identifier of the app (default: de.hambird.app)
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from typing import Optional

log = logging.getLogger("hambird.hub.push")

KEY_FILE = os.environ.get("HAMBIRD_HUB_APNS_KEY", "")
KEY_ID = os.environ.get("HAMBIRD_HUB_APNS_KEY_ID", "")
TEAM_ID = os.environ.get("HAMBIRD_HUB_APNS_TEAM_ID", "")
TOPIC = os.environ.get("HAMBIRD_HUB_APNS_TOPIC", "de.hambird.app")
HOSTS = {False: "https://api.push.apple.com", True: "https://api.sandbox.push.apple.com"}
TOKEN_LIFE_S = 40 * 60        # Apple accepts a token for an hour and dislikes a new one more often than every 20 minutes

_token: tuple[float, str] = (0.0, "")
_clients: dict = {}


def enabled() -> bool:
    return bool(KEY_FILE and KEY_ID and TEAM_ID and os.path.isfile(KEY_FILE))


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def provider_token(key_pem: bytes, key_id: str, team_id: str, now: float) -> str:
    """The signed token (JWT, ES256) that tells Apple which developer account is sending."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    head = _b64(json.dumps({"alg": "ES256", "kid": key_id}, separators=(",", ":")).encode())
    body = _b64(json.dumps({"iss": team_id, "iat": int(now)}, separators=(",", ":")).encode())
    key = serialization.load_pem_private_key(key_pem, password=None)
    r, s = decode_dss_signature(key.sign(f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"{head}.{body}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def payload(test: bool) -> dict:
    """What Apple delivers: fixed texts the app holds in its own languages. No call sign in here."""
    return {"aps": {"alert": {"title-loc-key": "push_title", "loc-key": "push_test" if test else "push_call"},
                    "sound": "default", "thread-id": "calls"}}


def _current_token(now: float) -> str:
    global _token
    if now - _token[0] > TOKEN_LIFE_S:
        with open(KEY_FILE, "rb") as f:
            _token = (now, provider_token(f.read(), KEY_ID, TEAM_ID, now))
    return _token[1]


async def send(apns: str, sandbox: bool, test: bool = False) -> Optional[bool]:
    """Asks Apple to notify one iPhone. True: accepted. False: Apple no longer knows the address,
    forget it. None: not sent or failed for another reason; the address stays."""
    if not enabled():
        return None
    try:
        import httpx

        now = time.time()
        client = _clients.get(sandbox)
        if client is None:
            client = _clients[sandbox] = httpx.AsyncClient(http2=True, base_url=HOSTS[sandbox], timeout=10)
        r = await client.post(f"/3/device/{apns}", json=payload(test), headers={
            "authorization": "bearer " + _current_token(now), "apns-topic": TOPIC, "apns-push-type": "alert",
            "apns-priority": "10", "apns-expiration": str(int(now) + 3600), "apns-collapse-id": "call"})
        if r.status_code == 200:
            return True
        reason = ""
        try:
            reason = r.json().get("reason", "")
        except ValueError:
            pass
        log.warning("push refused by Apple: %s %s", r.status_code, reason)
        return False if r.status_code == 410 or reason in ("BadDeviceToken", "Unregistered", "DeviceTokenNotForTopic") else None
    except Exception as e:  # noqa: BLE001 - push must never take the hub down
        log.warning("push failed: %s", e)
        return None
