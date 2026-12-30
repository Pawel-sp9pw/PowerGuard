#!/bin/bash
set -euo pipefail
# Run inside Debian LXC as root.
ref="${1:-origin/main}"
apt-get update
apt-get install -y python3 git ca-certificates
id powerguard >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin powerguard
install -d -o powerguard -g powerguard -m 750 /var/lib/powerguard
if [ ! -d /opt/powerguard/.git ]; then
  git clone https://github.com/Pawel-sp9pw/PowerGuard.git /opt/powerguard
fi
git -C /opt/powerguard fetch --tags origin
git -C /opt/powerguard checkout --detach "$ref"
cat >/etc/systemd/system/powerguard.service <<'EOF'
[Unit]
Description=PowerGuard monitoring
After=network-online.target
Wants=network-online.target
[Service]
User=powerguard
ExecStart=/usr/bin/python3 /opt/powerguard/powerguard.py --data /var/lib/powerguard
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/powerguard
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now powerguard
