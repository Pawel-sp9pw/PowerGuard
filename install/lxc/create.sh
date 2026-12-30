#!/bin/bash
set -euo pipefail
# Run on PiMox/Proxmox host. Provide a trusted matching Debian template.
if [ "$#" -lt 7 ] || [ "$#" -gt 8 ]; then
  echo "Usage: $0 CTID TEMPLATE STORAGE BRIDGE IP/CIDR|dhcp GATEWAY|- REF [CERT_DNS_NAME]" >&2
  exit 2
fi
id="$1"; template="$2"; storage="$3"; bridge="$4"; ip="$5"; gateway="$6"; ref="$7"
case "$(uname -m)" in
 aarch64|arm64) arch=arm64;;
 x86_64) arch=amd64;;
 *) echo "Unsupported host architecture" >&2; exit 1;;
esac
[[ "$id" =~ ^[0-9]+$ && ( "$ip" == */* || "$ip" == dhcp ) ]] || { echo "Invalid CTID or IP/CIDR"; exit 2; }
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
opts=(--arch "$arch" --ostype debian --hostname powerguard --unprivileged 1 --cores 1 --memory 512 --swap 128 --rootfs "$storage:4" --onboot 1)
if [ "$arch" = arm64 ] && [ "$ip" = dhcp ]; then
  # Generic Debian ARM64 rootfs often lacks /etc/network; avoid PVE's
  # interfaces writer during post_create_hook. Configure only the new CT.
  pct create "$id" "$template" "${opts[@]}"
  pct start "$id"
  actual=$(pct exec "$id" -- dpkg --print-architecture)
  [ "$actual" = "$arch" ] || { echo "Template architecture mismatch" >&2; exit 1; }
  pct exec "$id" -- bash -e -c '
    install -d /etc/network
    if [ -x /lib/systemd/systemd-networkd ] || [ -x /usr/lib/systemd/systemd-networkd ]; then
      install -d /etc/systemd/network
      printf "[Match]\nName=eth0\n\n[Network]\nDHCP=ipv4\n" >/etc/systemd/network/00-powerguard.network
      systemctl enable systemd-networkd.service
      if systemctl cat networking.service >/dev/null 2>&1; then
        systemctl disable networking.service
      fi
    elif ! command -v ifup >/dev/null; then
      echo "Template lacks both systemd-networkd and ifupdown" >&2
      exit 1
    fi
  '
  pct shutdown "$id" --timeout 60
  pct set "$id" --net0 "name=eth0,bridge=$bridge,ip=dhcp,firewall=1"
  pct start "$id"
else
  net="name=eth0,bridge=$bridge,ip=$ip,firewall=1"
  if [ "$ip" != dhcp ]; then net="$net,gw=$gateway"; fi
  pct create "$id" "$template" "${opts[@]}" --net0 "$net"
  pct start "$id"
  actual=$(pct exec "$id" -- dpkg --print-architecture)
  [ "$actual" = "$arch" ] || { echo "Template architecture mismatch" >&2; exit 1; }
fi
if [ "$ip" = dhcp ]; then
  leased=""
  for i in {1..60}; do
    leased=$(pct exec "$id" -- ip -4 -o addr show dev eth0 scope global 2>/dev/null | awk '{split($4,a,"/");print a[1];exit}' || true)
    [ -z "$leased" ] || break
    sleep 2
  done
  [ -n "$leased" ] || { echo "No DHCP IPv4 address. CT retained for diagnostics: pct exec $id -- ip a" >&2; exit 1; }
  echo "DHCP address: $leased"
  pct config "$id" | grep '^net0:'
  certname="${8:-$leased}"
else
  certname="${8:-${ip%/*}}"
fi
pct exec "$id" -- bash -c 'apt-get update && apt-get install -y git ca-certificates && git clone https://github.com/Pawel-sp9pw/PowerGuard.git /opt/powerguard'
pct exec "$id" -- git -C /opt/powerguard fetch --tags origin
pct exec "$id" -- git -C /opt/powerguard checkout --detach "$ref"
pct exec "$id" -- bash /opt/powerguard/install/lxc/install.sh "$ref" "$certname"
