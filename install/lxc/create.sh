#!/bin/bash
set -euo pipefail
# Run on Proxmox host; choose an existing Debian template and storage.
if [ "$#" -ne 4 ]; then
  echo "Usage: $0 CTID TEMPLATE STORAGE BRIDGE" >&2
  exit 2
fi
id="$1"; template="$2"; storage="$3"; bridge="$4"
pct create "$id" "$template" --hostname powerguard --unprivileged 1 --cores 1 --memory 512 --rootfs "$storage:4" --net0 "name=eth0,bridge=$bridge,ip=dhcp" --onboot 1
pct start "$id"
pct exec "$id" -- bash -c 'apt-get update && apt-get install -y git ca-certificates && git clone https://github.com/Pawel-sp9pw/PowerGuard.git /opt/powerguard && bash /opt/powerguard/install/lxc/install.sh'
