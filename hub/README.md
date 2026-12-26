# HamBird hub

The public side of HamBird, running as `svr.hambird.de`. It connects the station next to the radio
with the [app](../app) and gives the website its numbers.

- **Station:** the [HamBird server](../server) connects outwards to `/ws/station` with a station key and
  reports its state, the stations heard and the calls. Nothing has to be opened in the station's network.
- **App:** registers a call sign with `POST /api/register` and receives a token. It keeps `/ws/app` open,
  sends the token as its first message and is told about calls for its call sign, including those of the
  last 24 hours it missed.
  For the two lists the user keeps on the phone the app can ask for the name that goes with a call sign
  (`POST /api/name` with its token and `call`): the hub passes the question to the station and keeps nothing.
  A registered call sign may ask 60 times an hour.
- **Website:** `GET /api/status` returns whether the station is online and listening, and three counts:
  call signs heard, call signs registered, calls triggered. No call signs.

There are no accounts and the hub holds no register of call signs. When somebody registers, the hub asks
the station whether the call sign is in its register (that of the German Bundesnetzagentur); while no
station is connected nothing can be registered. Every name comes from the station too: the first name, or
the whole name if its operator switched that on in the dashboard. The hub keeps the name of a registered
call sign and those in the calls of the last 24 hours, nothing else. The operator of the station can delete a
registration from the dashboard: the hub then drops the call sign with its devices, its name and the calls
waiting for it, and the app has to register again. The limits are 10 registrations per hour and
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
`app/android/app/src/main/res/raw/` and `app/ios/HamBird/` before the app is built.

The `app_cert.p12` for `svr.hambird.de` is in this repository, so that a build from source can use that hub.
It holds the certificate of the app and its key, with the password above; every released app carries the
same file, so nothing is given away that was not public already. The key of the authority (`app-ca.key`)
stays on the server and never belongs in a repository: whoever has it can issue certificates.

**An app of your own needs a certificate of its own.** Do not ship the `app_cert.p12` of this repository in
an app you publish yourself, and do not use it for a hub of your own: run the commands above, give your hub
your `app-ca.pem` and build your app with your `app_cert.p12`. Then your hub admits only your app, and a
change of the HamBird certificate does not lock your users out.

A build without the file works with hubs that do not ask for a certificate. When
the certificate is replaced, every installed app has to be updated.

## Push for iPhones

iOS does not let an app keep `/ws/app` open in the background. The iPhone app therefore hands in the address
Apple issued for it (`POST /api/push` with its token, `apns` and `sandbox`; an empty `apns` takes it back).
When a call comes in for a call sign, the hub asks Apple to notify the iPhones registered for it whose app is
not connected at that moment.

- The notification carries fixed texts the app holds itself (`push_title`, `push_call`, `push_test`) and no
  call sign. Apple learns that and when an iPhone was notified, not who called whom.
- The hub keeps the address beside the hash of the device token and deletes it with the registration, when the
  app takes it back, and when Apple says it is no longer valid.
- Nothing is sent to Apple until a key is set up. It needs an Apple developer account: create a key for the
  Apple Push Notifications service there, put the `.p8` file on the server readable by the hub only, and set

      HAMBIRD_HUB_APNS_KEY=/etc/hambird-hub/AuthKey_XXXXXXXXXX.p8
      HAMBIRD_HUB_APNS_KEY_ID=XXXXXXXXXX
      HAMBIRD_HUB_APNS_TEAM_ID=YYYYYYYYYY

  `HAMBIRD_HUB_APNS_TOPIC` is the bundle identifier of the app and defaults to `de.hambird.app`. The key file
  is a secret and does not belong in the repository.
- `requirements.txt` lists `httpx[http2]` and `cryptography` for this; the hub starts without them as long as
  no key is set.

- **A call sign for a review of the app.** Whoever reviews the app for a store has no call sign in the
  register. Set `HAMBIRD_HUB_REVIEW_CALL=<call sign>` in `/etc/hambird-hub.env` and an app that registers
  with it is let in without the register and shown an invented station, calls and stations heard
  (`hambird_hub/demo.py`). Nothing is stored or counted for it, the station is not told, and nothing the
  station says reaches it. Pick a call sign that is assigned to nobody. Unset, the default, there is none.

## Running

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    HAMBIRD_HUB_STATION_KEY=... .venv/bin/uvicorn hambird_hub.app:app --host 127.0.0.1 --port 8470

Tests (need `httpx`): `PYTHONPATH=. python -m unittest tests/test_hub.py`

## Installation behind Apache

The installer does all of the following, on Debian/Ubuntu and RHEL-like systems, and can be run again to
update:

    sudo hub/deploy/install.sh --domain svr.example.org --station-ip 198.51.100.7

It creates the station key and the certificate of the app if they are missing and says where they are.
Without a certificate for the name it first sets up port 80 only and names the `certbot` command to run;
running it once more then writes the TLS virtual host. `--help` lists the options (`--open`, `--site`,
`--no-apache`).

[deploy/hambird-hub.service](deploy/hambird-hub.service) runs the hub from `/opt/hambird-hub` under a
dynamic user with its database in `/var/lib/hambird-hub`; the station key is in `/etc/hambird-hub.env`.
[deploy/svr.hambird.de.conf](deploy/svr.hambird.de.conf) is the virtual host; `certbot --apache -d svr.hambird.de`
adds TLS. Neither the hub nor the virtual host keeps an access log.

## License

[MIT License](LICENSE).
