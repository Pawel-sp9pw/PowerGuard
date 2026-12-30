#!/bin/bash
set -euo pipefail
# On a Proxmox node, after cloning PowerGuard. Config and certificate provided locally.
[ "$#" -eq 1 ] || { echo "Usage: $0 /root/agent-config.json"; exit 2; }
root=$(cd "$(dirname "$0")/../.." && pwd)
apt-get update
apt-get install -y python3
id powerguard-agent >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin powerguard-agent
install -d -m 755 /opt/powerguard-agent
install -d -m 750 -o root -g powerguard-agent /etc/powerguard-agent
install -m 644 "$root/telemetry.py" /opt/powerguard-agent/telemetry.py
install -m 644 "$root/local_rehearsal.py" /opt/powerguard-agent/local_rehearsal.py
install -d -m 750 -o powerguard-agent -g powerguard-agent /var/lib/powerguard-agent
install -d -m 755 /opt/powerguard-agent/agents/proxmox
install -m 644 "$root/agents/proxmox/agent.py" /opt/powerguard-agent/agents/proxmox/agent.py
# Config must use an absolute path for ca_file, readable by powerguard-agent.
install -m 640 -o root -g powerguard-agent "$1" /etc/powerguard-agent/config.json
cat >/etc/systemd/system/powerguard-agent.service <<'EOF'
[Unit]
Description=PowerGuard central heartbeat
After=network-online.target
Wants=network-online.target
[Service]
User=powerguard-agent
ExecStart=/usr/bin/python3 /opt/powerguard-agent/agents/proxmox/agent.py --config /etc/powerguard-agent/config.json
Restart=always
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/powerguard-agent
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable powerguard-agent
systemctl restart powerguard-agent
