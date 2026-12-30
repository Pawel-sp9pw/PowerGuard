#!/bin/bash
set -euo pipefail
# Run as root inside a Debian container. Usage: install.sh REF CERT_NAME
ref="$1"
certname="$2"
apt-get update
apt-get install -y python3 git ca-certificates openssl curl
san=$(python3 - "$certname" <<'PY'
import ipaddress,re,sys
s=sys.argv[1]
try:
    print("IP:"+str(ipaddress.ip_address(s)))
except ValueError:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}",s):
        raise SystemExit("Invalid DNS name")
    print("DNS:"+s)
PY
)
id powerguard >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin powerguard
install -d -o powerguard -g powerguard -m 750 /var/lib/powerguard
install -d -o root -g powerguard -m 750 /etc/powerguard
if [ ! -d /opt/powerguard/.git ]; then
  git clone https://github.com/Pawel-sp9pw/PowerGuard.git /opt/powerguard
fi
git -C /opt/powerguard fetch --tags origin
git -C /opt/powerguard checkout --detach "$ref"
if [ ! -e /etc/powerguard/central.json ]; then
  python3 /opt/powerguard/central.py init
fi
chgrp powerguard /etc/powerguard/central.json
chmod 640 /etc/powerguard/central.json
if [ ! -e /etc/powerguard/tls.crt ] && [ ! -e /etc/powerguard/tls.key ]; then
  umask 077
  openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days 825 -subj "/CN=$certname" -addext "subjectAltName=$san" -addext "basicConstraints=critical,CA:TRUE" -keyout /etc/powerguard/tls.key -out /etc/powerguard/tls.crt
fi
chgrp powerguard /etc/powerguard/tls.key /etc/powerguard/tls.crt
chmod 640 /etc/powerguard/tls.key
chmod 644 /etc/powerguard/tls.crt
cat >/etc/systemd/system/powerguard.service <<'EOF'
[Unit]
Description=PowerGuard central monitoring
After=network-online.target
Wants=network-online.target
[Service]
User=powerguard
ExecStart=/usr/bin/python3 /opt/powerguard/powerguard.py --data /var/lib/powerguard --bind 0.0.0.0 --port 8443 --central-config /etc/powerguard/central.json --tls-cert /etc/powerguard/tls.crt --tls-key /etc/powerguard/tls.key
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/powerguard
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable powerguard
systemctl restart powerguard
for i in {1..20}; do
  if curl --silent --fail --max-time 2 --cacert /etc/powerguard/tls.crt "https://$certname:8443/healthz" >/dev/null; then
    echo "Dashboard: https://$certname:8443"
    echo "Public certificate: /etc/powerguard/tls.crt"
    echo "Register Windows UPS: python3 /opt/powerguard/central.py add windows-ups --role ups"
    exit 0
  fi
  sleep 1
done
journalctl -u powerguard -n 30 --no-pager
exit 1
