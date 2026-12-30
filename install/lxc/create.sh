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
# Fail before allocating a disk if the CTID, bridge, storage or template is invalid.
if ! pvesh get /cluster/nextid --vmid "$id" >/dev/null; then
  echo "CTID $id unavailable (or cluster check failed)." >&2; exit 1
fi
ip link show "$bridge" >/dev/null
pvesm status --storage "$storage" --content rootdir | awk -v s="$storage" '$1==s && $3=="active"{ok=1} END{exit !ok}' || { echo "Rootfs storage unavailable: $storage" >&2; exit 1; }
if [ "$template" = auto ]; then
  template=$(pveam list local | awk -v arch="$arch" '$1 ~ /debian/ && $1 ~ arch && $1 ~ /\.tar\.(xz|zst|gz)$/ {print $1}' | sort -V | tail -n 1)
  [ -n "$template" ] || { echo "No Debian template explicitly marked $arch in local; provide a trusted template volume." >&2; exit 1; }
fi
template_path=$(pvesm path "$template")
[ -r "$template_path" ] || { echo "Template not found: $template; use pveam list local" >&2; exit 1; }
case "$arch:$template" in
  arm64:*amd64*|amd64:*arm64*) echo "Wrong template architecture" >&2; exit 1;;
esac
echo "Using $template ($arch), CTID $id, storage $storage"
pct create "$id" "$template" --arch "$arch" --ostype debian --hostname powerguard --unprivileged 1 --cores 1 --memory 512 --swap 128 --rootfs "$storage:4" --net0 "name=eth0,bridge=$bridge,ip=$ip,gw=$gateway,firewall=1" --onboot 1
pct start "$id"
actual=$(pct exec "$id" -- dpkg --print-architecture)
[ "$actual" = "$arch" ] || { echo "Template architecture mismatch" >&2; exit 1; }
pct exec "$id" -- bash -c 'apt-get update && apt-get install -y git ca-certificates && git clone https://github.com/Pawel-sp9pw/PowerGuard.git /opt/powerguard'
pct exec "$id" -- git -C /opt/powerguard fetch --tags origin
pct exec "$id" -- git -C /opt/powerguard checkout --detach "$ref"
pct exec "$id" -- bash /opt/powerguard/install/lxc/install.sh "$ref" "${ip%/*}"
