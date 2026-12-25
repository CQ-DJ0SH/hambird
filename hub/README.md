# HamBird hub

The public side of HamBird, running as `svr.hambird.de`. It connects the station next to the radio
with the [app](../app) and gives the website its numbers.

- **Station:** the [HamBird server](../server) connects outwards to `/ws/station` with a station key and
  reports its state, the stations heard and the calls. Nothing has to be opened in the station's network.
- **App:** registers a call sign with `POST /api/register` and receives a token. It keeps `/ws/app` open,
  sends the token as its first message and is told about calls for its call sign, including those of the
  last 30 days it missed.
- **Website:** `GET /api/status` returns whether the station is online and listening, and three counts:
  call signs heard, call signs registered, calls triggered. No call signs.

There are no accounts. A call sign can be registered only if it is in the file `callsigns.txt` (one per
line: call sign, tab, first name; taken from the register of the German Bundesnetzagentur as tmv71-remote
caches it). Without that file nothing can be registered. The first name goes to the app with the
registration; nothing else of the register is kept here. The limits are 10 registrations per hour and
address and 5 devices per call sign. Call signs heard are stored as
salted hashes only, enough to count them. A registration not used for 180 days is removed.

## The certificate of the app

The proxy can ask the app for a client certificate, so that only builds of the app that carry it can
register and connect. One certificate is shared by all installations: it keeps scanners and other
clients away, but anyone who takes the app apart can read it, so it is no proof of who a user is.

    openssl req -x509 -newkey rsa:3072 -nodes -keyout app-ca.key -out app-ca.pem -days 3650 -subj "/O=HamBird/CN=HamBird App CA"
    openssl req -newkey rsa:2048 -nodes -keyout app.key -out app.csr -subj "/O=HamBird/CN=HamBird Android App"
    printf "basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=clientAuth\n" > ext.cnf
    openssl x509 -req -in app.csr -CA app-ca.pem -CAkey app-ca.key -CAcreateserial -out app.pem -days 3650 -extfile ext.cnf
    openssl pkcs12 -export -inkey app.key -in app.pem -name hambird-app -out app_cert.p12 -passout pass:hambird-app \
        -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1

`app-ca.pem` goes to `/etc/hambird-hub/` on the server (see `deploy/svr.hambird.de.conf`), `app_cert.p12` to
`app/android/app/src/main/res/raw/` before the app is built. Neither the keys nor the `.p12` belong in the
repository. A build without the file works with hubs that do not ask for a certificate. When the certificate
is replaced, every installed app has to be updated.

## Running

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    HAMBIRD_HUB_STATION_KEY=... .venv/bin/uvicorn hambird_hub.app:app --host 127.0.0.1 --port 8470

Tests (need `httpx`): `PYTHONPATH=. python -m unittest tests/test_hub.py`

## Installation behind Apache

[deploy/hambird-hub.service](deploy/hambird-hub.service) runs the hub from `/opt/hambird-hub` under a
dynamic user with its database in `/var/lib/hambird-hub`; the station key is in `/etc/hambird-hub.env`.
[deploy/svr.hambird.de.conf](deploy/svr.hambird.de.conf) is the virtual host; `certbot --apache -d svr.hambird.de`
adds TLS. Neither the hub nor the virtual host keeps an access log.
