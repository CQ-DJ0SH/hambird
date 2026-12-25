#!/usr/bin/env bash
# Installs or updates the HamBird hub on the public server (the DMZ side), behind Apache.
#
#   sudo hub/deploy/install.sh --domain svr.example.org [options]
#
#   --domain NAME        host name of the hub (required)
#   --site URL           where every other address is sent to (default: https://hambird.de/)
#   --station-ip ADDR    take the link of the station from this public address only
#   --callsigns FILE     register of call signs (one per line: call sign, tab, first name);
#                        without it nothing can be registered
#   --open               no certificate of the app: any build of the app can use this hub
#   --no-apache          install the hub only and leave the web server alone
#
# It can be run again at any time: the code is replaced, while the station key, the certificate
# of the app, the database and the certificate of the web server stay as they are.
# Debian/Ubuntu and RHEL/Rocky/Alma/Fedora. Run it from a checkout of the repository.
set -euo pipefail

DOMAIN="" SITE="https://hambird.de/" STATION_IP="" CALLSIGNS="" OPEN=0 APACHE=1
while [ $# -gt 0 ]; do
    case "$1" in
        --domain) DOMAIN="$2"; shift 2 ;;
        --site) SITE="$2"; shift 2 ;;
        --station-ip) STATION_IP="$2"; shift 2 ;;
        --callsigns) CALLSIGNS="$2"; shift 2 ;;
        --open) OPEN=1; shift ;;
        --no-apache) APACHE=0; shift ;;
        -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done
say() { printf '\n== %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run as root (sudo)"
[[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || die "--domain is missing or not a host name"
[[ "$SITE" =~ ^https?://[A-Za-z0-9./_-]+$ ]] || die "--site is not an address"
[ -z "$STATION_IP" ] || [[ "$STATION_IP" =~ ^[0-9a-fA-F.:]+$ ]] || die "--station-ip is not an address"
[ -z "$CALLSIGNS" ] || [ -r "$CALLSIGNS" ] || die "cannot read $CALLSIGNS"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$SRC/hambird_hub/app.py" ] || die "run this from a checkout: $SRC/hambird_hub is missing"

# ---- packages -------------------------------------------------------------------------------
say "Packages"
if command -v apt-get >/dev/null; then
    WEB=apache2 CONF_DIR=/etc/apache2/sites-available
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq python3 python3-venv openssl $([ $APACHE = 1 ] && echo apache2 certbot python3-certbot-apache)
    [ $APACHE = 0 ] || a2enmod -q ssl rewrite headers proxy proxy_http proxy_wstunnel >/dev/null
elif command -v dnf >/dev/null; then
    WEB=httpd CONF_DIR=/etc/httpd/conf.d
    dnf install -y -q python3 openssl $([ $APACHE = 1 ] && echo httpd mod_ssl)
    if [ $APACHE = 1 ] && ! command -v certbot >/dev/null; then
        dnf install -y -q certbot python3-certbot-apache || echo "certbot is not in the enabled repositories (EPEL has it); install it by hand"
    fi
else
    die "neither apt-get nor dnf found"
fi

# ---- the hub --------------------------------------------------------------------------------
say "Hub in /opt/hambird-hub"
install -d /opt/hambird-hub /etc/hambird-hub
rm -rf /opt/hambird-hub/hambird_hub
cp -R "$SRC/hambird_hub" /opt/hambird-hub/
cp "$SRC/requirements.txt" /opt/hambird-hub/
find /opt/hambird-hub/hambird_hub -name __pycache__ -prune -exec rm -rf {} +
[ -x /opt/hambird-hub/.venv/bin/python ] || python3 -m venv /opt/hambird-hub/.venv
/opt/hambird-hub/.venv/bin/pip install -q --upgrade pip
/opt/hambird-hub/.venv/bin/pip install -q -r /opt/hambird-hub/requirements.txt

NEW_KEY=0
if ! grep -q '^HAMBIRD_HUB_STATION_KEY=.' /etc/hambird-hub.env 2>/dev/null; then
    umask 077
    printf 'HAMBIRD_HUB_STATION_KEY=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" >> /etc/hambird-hub.env
    NEW_KEY=1
fi
chmod 600 /etc/hambird-hub.env

install -m 644 "$SRC/deploy/hambird-hub.service" /etc/systemd/system/hambird-hub.service
systemctl daemon-reload
systemctl enable -q hambird-hub
systemctl restart hambird-hub
if [ -n "$CALLSIGNS" ]; then
    # the state directory belongs to the dynamic user of the service; it exists once the service ran
    install -m 644 "$CALLSIGNS" /var/lib/private/hambird-hub/callsigns.txt 2>/dev/null \
        || install -m 644 "$CALLSIGNS" /var/lib/hambird-hub/callsigns.txt
    systemctl restart hambird-hub
fi
for _ in 1 2 3 4 5 6 7 8 9 10; do
    python3 -c 'import urllib.request as u; u.urlopen("http://127.0.0.1:8470/api/status", timeout=2)' 2>/dev/null && break
    sleep 1
done
python3 -c 'import urllib.request as u; u.urlopen("http://127.0.0.1:8470/api/status", timeout=2)' \
    || die "the hub does not answer on 127.0.0.1:8470; see: journalctl -u hambird-hub"
echo "the hub answers on 127.0.0.1:8470"

# ---- the certificate of the app -------------------------------------------------------------
NEW_CERT=0
if [ $OPEN = 0 ] && [ ! -f /etc/hambird-hub/app-ca.pem ]; then
    say "Certificate of the app"
    ( cd /etc/hambird-hub && umask 077
      openssl req -x509 -newkey rsa:3072 -nodes -keyout app-ca.key -out app-ca.pem -days 3650 -subj "/O=HamBird/CN=HamBird App CA" 2>/dev/null
      openssl req -newkey rsa:2048 -nodes -keyout app.key -out app.csr -subj "/O=HamBird/CN=HamBird App" 2>/dev/null
      printf 'basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=clientAuth\n' > ext.cnf
      openssl x509 -req -in app.csr -CA app-ca.pem -CAkey app-ca.key -CAcreateserial -out app.pem -days 3650 -extfile ext.cnf 2>/dev/null
      # old algorithms on purpose: Android's and iOS' readers of this file know no others
      openssl pkcs12 -export -inkey app.key -in app.pem -name hambird-app -out app_cert.p12 -passout pass:hambird-app \
          -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1 2>/dev/null \
        || openssl pkcs12 -export -legacy -inkey app.key -in app.pem -name hambird-app -out app_cert.p12 -passout pass:hambird-app \
          -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1
      rm -f app.csr ext.cnf
      chmod 644 app-ca.pem )
    NEW_CERT=1
fi

# ---- Apache ---------------------------------------------------------------------------------
TLS=0
if [ $APACHE = 1 ]; then
    say "Apache"
    CONF="$CONF_DIR/hambird-hub.conf"
    other="$(grep -lsE "ServerName[[:space:]]+$DOMAIN\$" "$CONF_DIR"/*.conf 2>/dev/null | grep -v "^$CONF\$" || true)"
    [ -z "$other" ] || die "$DOMAIN is already set up in: $(echo $other). Remove that or use --no-apache."
    [ -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ] && TLS=1
    DOMAIN="$DOMAIN" SITE="$SITE" STATION_IP="$STATION_IP" OPEN=$OPEN TLS=$TLS \
    python3 - "$SRC/deploy/svr.hambird.de.conf" "$CONF" <<'PY'
import os, re, sys
domain, site, ip = os.environ["DOMAIN"], os.environ["SITE"], os.environ["STATION_IP"]
text = open(sys.argv[1]).read()
if os.environ["TLS"] != "1":
    # no certificate yet: only a plain virtual host that certbot can prove the name with
    text = f"# HamBird hub, before its certificate exists. Run the installer again afterwards.\n<VirtualHost *:80>\n    ServerName {domain}\n    ErrorLog /dev/null\n    CustomLog /dev/null common\n</VirtualHost>\n"
else:
    def drop(block_start: str, lines: int) -> None:
        global text
        rows = text.split("\n")
        at = next(i for i, row in enumerate(rows) if block_start in row)
        text = "\n".join(rows[:at] + rows[at + lines + 1:])       # the block and the empty line after it
    if ip:
        text = text.replace("203.0.113.10", ip)
    else:
        drop("# The link of the station is taken from one address only", 5)
    if os.environ["OPEN"] == "1":
        drop("# The app shows a certificate signed by the app CA", 9)
    text = text.replace("https://hambird.de/", site if site.endswith("/") else site + "/")
    text = text.replace("svr.hambird.de", domain)
    text = re.sub(r"^    # (SSLCertificateFile|SSLCertificateKeyFile|Include) ", r"    \1 ", text, flags=re.M)
    text = text.replace("    # added by certbot:\n", "")
open(sys.argv[2], "w").write(text)
PY
    [ "$WEB" = apache2 ] && a2ensite -q hambird-hub >/dev/null
    if [ $TLS = 1 ] && [ ! -f /etc/letsencrypt/options-ssl-apache.conf ]; then
        sed -i '/Include \/etc\/letsencrypt\/options-ssl-apache.conf/d' "$CONF"
    fi
    if command -v apachectl >/dev/null; then CHECK="apachectl configtest"; else CHECK="apache2ctl configtest"; fi
    $CHECK 2>&1 | tail -1 | grep -q "Syntax OK" || { $CHECK || true; die "the Apache configuration has an error; $CONF was written"; }
    systemctl enable -q "$WEB"
    systemctl reload "$WEB" 2>/dev/null || systemctl restart "$WEB"
    if command -v setsebool >/dev/null && [ "$(getenforce 2>/dev/null)" = Enforcing ]; then
        setsebool -P httpd_can_network_connect 1       # lets Apache reach the hub on 127.0.0.1:8470
    fi
fi

# ---- what is left to do ---------------------------------------------------------------------
say "Done"
echo "Hub:          /opt/hambird-hub, service hambird-hub, database in /var/lib/hambird-hub"
echo "Station key:  in /etc/hambird-hub.env (readable by root only)$([ $NEW_KEY = 1 ] && echo ', newly created')."
echo "              Enter it in the dashboard of the HamBird server under Settings, together with"
echo "              wss://$DOMAIN/ws/station"
[ -n "$CALLSIGNS" ] || [ -s /var/lib/hambird-hub/callsigns.txt ] || [ -s /var/lib/private/hambird-hub/callsigns.txt ] || \
    echo "Call signs:   none yet. Copy the register to /var/lib/hambird-hub/callsigns.txt (or run again with --callsigns), else nobody can register."
if [ $OPEN = 0 ]; then
    echo "App:          builds need /etc/hambird-hub/app_cert.p12$([ $NEW_CERT = 1 ] && echo ' (newly created)'): copy it to"
    echo "              app/android/app/src/main/res/raw/ and app/ios/HamBird/ before building. Keep app-ca.key here."
fi
if [ $APACHE = 1 ] && [ $TLS = 0 ]; then
    echo "TLS:          no certificate for $DOMAIN yet. Port 80 must reach this machine, then run"
    echo "                  certbot certonly --apache -d $DOMAIN"
    echo "              and this installer once more with the same options. Until then the hub is not reachable from outside."
elif [ $APACHE = 1 ]; then
    echo "Web server:   https://$DOMAIN/api/status should answer now; open port 443 in the firewall."
    [ -n "$STATION_IP" ] || echo "              The link of the station is open to every address; --station-ip narrows it."
fi
