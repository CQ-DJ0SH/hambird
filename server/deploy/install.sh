#!/usr/bin/env bash
# Installs or updates the HamBird server with its dashboard, on the machine next to the radio
# (a Raspberry Pi with tmv71-remote, for example).
#
#   sudo server/deploy/install.sh [options]
#
#   --port N           port of the dashboard (default: 8460)
#   --tmv71 URL        where tmv71-remote reports its recognitions
#                      (default: wss://127.0.0.1:8443/ws/callsign?client=hambird)
#   --simulate         allow test recognitions through POST /api/simulate
#
# The link to the public hub and its station key are entered in the dashboard under Settings;
# they are kept in /var/lib/hambird-server. It can be run again at any time: the code is
# replaced, the data and the settings stay. Debian/Raspberry Pi OS and RHEL-like systems.
# Run it from a checkout of the repository.
set -euo pipefail

PORT=8460 TMV71="" SIMULATE=0
while [ $# -gt 0 ]; do
    case "$1" in
        --port) PORT="$2"; shift 2 ;;
        --tmv71) TMV71="$2"; shift 2 ;;
        --simulate) SIMULATE=1; shift ;;
        -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done
say() { printf '\n== %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run as root (sudo)"
[[ "$PORT" =~ ^[0-9]{2,5}$ ]] || die "--port is not a port"
[ -z "$TMV71" ] || [[ "$TMV71" =~ ^wss?://[^[:space:]]+$ ]] || die "--tmv71 must start with ws:// or wss://"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$SRC/hambird_server/app.py" ] || die "run this from a checkout: $SRC/hambird_server is missing"

say "Packages"
if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq python3 python3-venv
elif command -v dnf >/dev/null; then
    dnf install -y -q python3
else
    die "neither apt-get nor dnf found"
fi

say "Server in /opt/hambird-server"
install -d /opt/hambird-server
rm -rf /opt/hambird-server/hambird_server /opt/hambird-server/static
cp -R "$SRC/hambird_server" "$SRC/static" /opt/hambird-server/
cp "$SRC/requirements.txt" /opt/hambird-server/
find /opt/hambird-server/hambird_server -name __pycache__ -prune -exec rm -rf {} +
[ -x /opt/hambird-server/.venv/bin/python ] || python3 -m venv /opt/hambird-server/.venv
/opt/hambird-server/.venv/bin/pip install -q --upgrade pip
/opt/hambird-server/.venv/bin/pip install -q -r /opt/hambird-server/requirements.txt

# Settings that differ from the unit go into the environment file; what is there stays.
umask 077
touch /etc/hambird-server.env
chmod 600 /etc/hambird-server.env
setting() {     # setting NAME VALUE: sets or replaces one line of the environment file
    grep -v "^$1=" /etc/hambird-server.env > /etc/hambird-server.env.new || true
    printf '%s=%s\n' "$1" "$2" >> /etc/hambird-server.env.new
    mv /etc/hambird-server.env.new /etc/hambird-server.env
}
[ -z "$TMV71" ] || setting HAMBIRD_TMV71_WS "$TMV71"
[ $SIMULATE = 0 ] || setting HAMBIRD_SIMULATE 1

sed "s/--port 8460/--port $PORT/" "$SRC/deploy/hambird-server.service" > /etc/systemd/system/hambird-server.service
chmod 644 /etc/systemd/system/hambird-server.service
systemctl daemon-reload
systemctl enable -q hambird-server
systemctl restart hambird-server
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$PORT/api/state', timeout=2)" 2>/dev/null && break
    sleep 1
done
python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:$PORT/api/state', timeout=2)" \
    || die "the server does not answer on port $PORT; see: journalctl -u hambird-server"

say "Done"
ADDR="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo "Dashboard:   http://${ADDR:-this-machine}:$PORT/   (LAN only, there is no sign-in: do not open this port to the internet)"
echo "Settings:    the gear at the top of the dashboard: address of tmv71-remote, of the public hub"
echo "             (wss://<hub>/ws/station) and the station key from /etc/hambird-hub.env on the hub."
echo "Data:        /var/lib/hambird-server, service hambird-server, log: journalctl -u hambird-server"
