#!/bin/bash
set -euo pipefail
# Run on PiMox/Proxmox host. Provide a trusted matching Debian template.
if [ "$#" -ne 7 ]; then
  echo "Usage: $0 CTID TEMPLATE STORAGE BRIDGE IP/CIDR GATEWAY REF" >&2
  exit 2
fi
id="$1"; template="$2"; storage="$3"; bridge="$4"; ip="$5"; gateway="$6"; ref="$7"
case "$(uname -m)" in
 aarch64|arm64) arch=arm64;;
 x86_64) arch=amd64;;
 *) echo "Unsupported host architecture" >&2; exit 1;;
esac
[[ "$id" =~ ^[0-9]+$ && "$ip" == */* ]] || { echo "Invalid CTID or IP/CIDR"; exit 2; }
pct create "$id" "$template" --arch "$arch" --ostype debian --hostname powerguard --unprivileged 1 --cores 1 --memory 512 --swap 128 --rootfs "$storage:4" --net0 "name=eth0,bridge=$bridge,ip=$ip,gw=$gateway,firewall=1" --onboot 1
pct start "$id"
actual=$(pct exec "$id" -- dpkg --print-architecture)
[ "$actual" = "$arch" ] || { echo "Template architecture mismatch" >&2; exit 1; }
pct exec "$id" -- bash -c 'apt-get update && apt-get install -y git ca-certificates && git clone https://github.com/Pawel-sp9pw/PowerGuard.git /opt/powerguard'
pct exec "$id" -- bash /opt/powerguard/install/lxc/install.sh "$ref" "${ip%/*}"
