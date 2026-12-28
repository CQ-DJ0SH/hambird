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
#   --lora             let the service use the SPI bus and the GPIO lines, for a LoRa module (SX1262 or
#                      SX1268) that sends the frames; it is switched on and set up in the dashboard
#
# Without tmv71-remote the server can recognise the call signs itself, from a sound input that
# carries the audio of the receiver:
#   --audio DEVICE     ALSA device to listen to, as "arecord -L" names it (e.g. plughw:1,0)
#   --frequency MHZ    frequency the receiver is on, e.g. 439.425, to name the repeater
#   --callsigns FILE   register of call signs (one per line: call sign, tab, first name); only
#                      call signs in it are taken, which keeps mishearings out
#   --region de|us     spelling words and shape of the call signs (default: de)
#
# The link to the public hub and its station key are entered in the dashboard under Settings;
# they are kept in /var/lib/hambird-server. It can be run again at any time: the code is
# replaced, the data and the settings stay. Debian/Raspberry Pi OS and RHEL-like systems.
# Run it from a checkout of the repository.
set -euo pipefail

PORT=8460 TMV71="" SIMULATE=0 LORA=0 AUDIO="" FREQUENCY="" CALLSIGNS="" REGION=de
while [ $# -gt 0 ]; do
    case "$1" in
        --port) PORT="$2"; shift 2 ;;
        --tmv71) TMV71="$2"; shift 2 ;;
        --simulate) SIMULATE=1; shift ;;
        --lora) LORA=1; shift ;;
        --audio) AUDIO="$2"; shift 2 ;;
        --frequency) FREQUENCY="$2"; shift 2 ;;
        --callsigns) CALLSIGNS="$2"; shift 2 ;;
        --region) REGION="$2"; shift 2 ;;
        -h|--help) sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done
say() { printf '\n== %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run as root (sudo)"
[[ "$PORT" =~ ^[0-9]{2,5}$ ]] || die "--port is not a port"
[ -z "$TMV71" ] || [[ "$TMV71" =~ ^wss?://[^[:space:]]+$ ]] || die "--tmv71 must start with ws:// or wss://"
[ -z "$AUDIO" ] || [[ "$AUDIO" =~ ^[A-Za-z0-9_:,.=-]+$ ]] || die "--audio is not an ALSA device name"
[ -z "$FREQUENCY" ] || [[ "$FREQUENCY" =~ ^[0-9]{2,4}\.[0-9]{3,4}$ ]] || die "--frequency must look like 439.425"
[ -z "$CALLSIGNS" ] || [ -r "$CALLSIGNS" ] || die "cannot read $CALLSIGNS"
[ "$REGION" = de ] || [ "$REGION" = us ] || die "--region must be de or us"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$SRC/hambird_server/app.py" ] || die "run this from a checkout: $SRC/hambird_server is missing"

say "Packages"
if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq python3 python3-venv $([ -n "$AUDIO" ] && echo alsa-utils unzip curl)
elif command -v dnf >/dev/null; then
    dnf install -y -q python3 $([ -n "$AUDIO" ] && echo alsa-utils unzip curl)
else
    die "neither apt-get nor dnf found"
fi

say "Server in /opt/hambird-server"
install -d /opt/hambird-server
rm -rf /opt/hambird-server/hambird_server /opt/hambird-server/static /opt/hambird-server/unit-firmware/hambird
cp -R "$SRC/hambird_server" "$SRC/static" /opt/hambird-server/
# the firmware of a transmitter unit, which the dashboard can send to it
if [ -d "$SRC/../transmitter/hambird" ]; then
    install -d /opt/hambird-server/unit-firmware
    cp -R "$SRC/../transmitter/hambird" /opt/hambird-server/unit-firmware/
    rm -rf /opt/hambird-server/unit-firmware/hambird/__pycache__ /opt/hambird-server/unit-firmware/hambird/sim.py
fi
# the firmware in C is built first (transmitter/c/README.md); a file put into unit-firmware/bin by hand stays
if ls "$SRC"/../transmitter/c/build/pico/*.bin >/dev/null 2>&1; then
    install -d /opt/hambird-server/unit-firmware/bin
    cp "$SRC"/../transmitter/c/build/pico/*.bin /opt/hambird-server/unit-firmware/bin/
fi
cp "$SRC/requirements.txt" "$SRC/requirements-audio.txt" /opt/hambird-server/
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
if [ -n "$AUDIO" ]; then
    say "Stand-alone recognition on $AUDIO"
    /opt/hambird-server/.venv/bin/pip install -q -r /opt/hambird-server/requirements-audio.txt
    MODEL=vosk-model-small-de-0.15
    [ "$REGION" = us ] && MODEL=vosk-model-small-en-us-0.15
    if [ ! -d "/opt/hambird-server/models/$MODEL" ]; then
        install -d /opt/hambird-server/models
        echo "fetching the speech model $MODEL (about 50 MB) from alphacephei.com"
        curl -fsSL -o "/tmp/$MODEL.zip" "https://alphacephei.com/vosk/models/$MODEL.zip"
        unzip -q -o "/tmp/$MODEL.zip" -d /opt/hambird-server/models
        rm -f "/tmp/$MODEL.zip"
    fi
    chmod -R a+rX /opt/hambird-server/models
    setting HAMBIRD_SOURCE audio
    setting HAMBIRD_AUDIO_DEVICE "$AUDIO"
    setting HAMBIRD_VOSK_MODEL "/opt/hambird-server/models/$MODEL"
    setting HAMBIRD_ASR_REGION "$REGION"
    [ -z "$FREQUENCY" ] || setting HAMBIRD_FREQUENCY "$FREQUENCY"
    if [ -n "$CALLSIGNS" ]; then
        install -m 644 "$CALLSIGNS" /opt/hambird-server/callsigns.txt
        setting HAMBIRD_CALLSIGNS /opt/hambird-server/callsigns.txt
    fi
    # what was saved in the dashboard goes before the environment: switch it there as well
    for saved in /var/lib/private/hambird-server/connection.json /var/lib/hambird-server/connection.json; do
        [ -f "$saved" ] && [ ! -L "$saved" ] && AUDIO="$AUDIO" FREQUENCY="$FREQUENCY" python3 - "$saved" <<'PY' && break
import json, os, sys
c = json.load(open(sys.argv[1]))
c.update(source="audio", audio_device=os.environ["AUDIO"])
if os.environ["FREQUENCY"]:
    c["frequency"] = os.environ["FREQUENCY"]
open(sys.argv[1], "w").write(json.dumps(c))
PY
    done
    # the service runs as a user of its own: it needs the sound card, and room for the speech model
    install -d /etc/systemd/system/hambird-server.service.d
    printf '[Service]\nSupplementaryGroups=audio\nMemoryMax=700M\n' > /etc/systemd/system/hambird-server.service.d/audio.conf
fi
[ $SIMULATE = 0 ] || setting HAMBIRD_SIMULATE 1
if [ $LORA = 1 ]; then
    say "LoRa module"
    getent group spi >/dev/null && getent group gpio >/dev/null || die "--lora: the groups spi and gpio do not exist here (Raspberry Pi OS has them)"
    ls /dev/spidev* >/dev/null 2>&1 || echo "note: no /dev/spidev* yet; enable SPI (raspi-config, or dtparam=spi=on in config.txt) and reboot"
    install -d /etc/systemd/system/hambird-server.service.d
    printf '# the LoRa radio: SPI bus and GPIO lines\n[Service]\nSupplementaryGroups=spi gpio\n' > /etc/systemd/system/hambird-server.service.d/lora.conf
fi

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
[ -z "$AUDIO" ] || echo "Recognition: from the sound input $AUDIO; set its level so that speech is well above the noise (alsamixer)."
[ -z "$AUDIO" ] || [ -n "$CALLSIGNS" ] || grep -q '^HAMBIRD_CALLSIGNS=' /etc/hambird-server.env || echo "             No register of call signs: every read that looks like a call sign counts. --callsigns narrows it."
echo "Data:        /var/lib/hambird-server, service hambird-server, log: journalctl -u hambird-server"
