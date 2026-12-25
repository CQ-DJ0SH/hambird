# HamBird server

Follows the call sign recognition of [tmv71-remote](https://github.com/CQ-DJ0SH/tmv71-remote), infers calls
and the list of stations heard, and shows both on a dashboard. It is a separate service: it only reads the
WebSocket `/ws/callsign` of tmv71-remote and changes nothing there. It transmits nothing yet.

Status: first version. The logic has unit tests and the dashboard was tried with simulated recognitions;
the link to a running tmv71-remote was checked, but no real call has been observed yet.

## What it does

- **Stations heard:** every valid call sign is counted; the 16 heard last are what a HamBird broadcast frame carries.
- **Calls:** tmv71-remote reports single call signs, not "A calls B". A call is inferred from two different
  call signs within 20 s when at least one is a subscriber. If exactly one is a subscriber, it is the target;
  if both are, the one spoken first is. The same pair is not reported again for 5 minutes. This is a
  heuristic: an ordinary over that names a subscriber and another station also counts as a call.
- **Frames:** for every call and for the list, the dashboard shows the frame as the transmitter would send it
  (same layout as `firmware/lib/protocol`).
- **Subscribers:** the call signs to page, kept in `data/subscribers.json` and edited on the dashboard.

## Run

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    HAMBIRD_TMV71_WS=wss://127.0.0.1:8443/ws/callsign?client=hambird .venv/bin/uvicorn hambird_server.app:app --host 0.0.0.0 --port 8460

Then open `http://<host>:8460/`. Settings are environment variables, see `hambird_server/app.py`;
`HAMBIRD_SIMULATE=1` adds a field to the dashboard that feeds test recognitions.

To install it as a service, run the installer from a checkout on the machine next to the radio:

    sudo server/deploy/install.sh

It puts the server into `/opt/hambird-server` with the systemd unit `deploy/hambird-server.service`, keeps
its data in `/var/lib/hambird-server` and can be run again to update. `--help` lists its options.

Tests: `PYTHONPATH=. .venv/bin/python -m unittest tests/test_logic.py`

## Security

LAN only. There is no authentication, and anyone who reaches the port can edit the subscriber list and the
addresses the server connects to. Do not expose it to the internet. The station key can be set and cleared
in the dashboard, but it is never sent to a browser.

## Link to the public hub

The address of tmv71-remote, the address of the hub and the station key are entered in the dashboard under
Settings (the gear); they are saved in `connection.json` in the data directory, readable by the service only,
and the server connects anew at once. The environment variables give the values to start with.

With `HAMBIRD_HUB_WS=wss://svr.hambird.de/ws/station` and `HAMBIRD_HUB_KEY` set, the server also reports its
state, the stations heard and the calls to the [HamBird hub](../hub), and takes the call signs registered
through the app as subscribers in addition to those entered in the dashboard. The connection goes outwards;
nothing has to be opened in the local network.
