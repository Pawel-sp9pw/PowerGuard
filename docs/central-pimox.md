# PiMox central server (ARM64) — alpha.8

Run on a 64-bit PiMox host (aarch64), not inside a container. Choose a trusted Debian ARM64 LXC template already available on storage. The script does not silently download unverified third-party OS images. Use an unused CTID, with your storage and bridge. The host creation script on main supports DHCP and a DHCP reservation; with a changing IP, prefer a resolvable permanent DNS name for the certificate. Do not add this ARM64 container to a cross-architecture HA migration group.

Example only:
```bash
git clone https://github.com/Pawel-sp9pw/PowerGuard.git
cd PowerGuard
git checkout main
bash install/lxc/create.sh 220 local:vztmpl/debian-bookworm-20231124_arm64.tar.xz local vmbr0 dhcp - v0.1.0-alpha.8
```

The ARM64 DHCP path creates the CT without network settings first, then configures networking in the guest and attaches the DHCP interface. The assigned IPv4 and MAC are printed. Reserve that IPv4 on the DHCP server, or pass an optional eighth argument with a stable DNS name that already resolves to the container when the service is installed. No modifications are made to the original template or host networking.

Installer generates a unique admin password (displayed once), certificate and private key locally. Save password securely. Dashboard HTTPS port 8443; trust/verify the generated certificate out of band before entering credentials. Keep access restricted to management LAN/VPN; do not expose to Internet. No Docker or privileged LXC required. Old PiMox versions may require a compatible Debian template.

Preferred: use the central dashboard Klienci section to add or rotate a token, then download the individualized PowerShell pairing script (includes public cert and address; token is entered separately). Compare certificate hash with sha256sum /etc/powerguard/tls.crt on the CT console. Run script elevated on Windows with alpha.8 installed. It checks actual delivery. The following legacy manual method remains available for initial registrations (dashboard changes override CLI entries):

Inside CT:
```bash
python3 /opt/powerguard/central.py add windows-ups --role ups
```

Copy **only** /etc/powerguard/tls.crt to Windows via trusted transport, never tls.key. Run the repository's install/windows/connect-central.ps1 in elevated PowerShell on the Windows host after installing alpha.8 MSI:
```powershell
.\connect-central.ps1 -Server https://192.168.88.30:8443 -Certificate C:\Temp\powerguard.crt
```

Enter the agent token at prompt. It is stored locally in the restricted service profile; the Windows service retries uploads every five seconds. Local dashboard stays at 127.0.0.1:8080. No inbound port needed on Windows. The PiMox dashboard stores telemetry from all registered UPS agents, but charts currently show the fixed reference windows-ups only. A stale report becomes unknown, not a power failure.

For Proxmox heartbeat agents, add a unique ID with --role client in the CT. Create a local JSON file outside Git with keys server (HTTPS origin), id, token, ca_file (absolute path to trusted public cert readable by powerguard-agent). On each PVE host clone/tag checkout and run bash agents/proxmox/install.sh /root/agent-config.json. The service runs unprivileged and only reports reachability.

Update inside LXC: bash /opt/powerguard/install/lxc/update.sh v0.1.0-alpha.8 (or a newer reviewed release). Configuration and database remain outside Git. Existing single-node LXC installations must run install.sh with ref and fixed IP to switch to central mode.

Shutdown/HA is NOT implemented or enabled: the PiMox host is a cluster member, so clients must eventually persist and execute authorized local policies even after the central container or Windows sensor goes offline. Keep PiMox/network powered until other nodes are safely down. Do not infer the charge/runtime of other UPS units from Lupus readings. No physical PiMox deployment tested yet.

## Alpha.8
Use Klienci → Parowanie GUI to download JSON, then select configuration in the PowerGuard Start menu application. Enter token and trusted certificate file SHA-256 separately. No PowerShell needed. For Proxmox agents install from the alpha.8 source. Plan awaryjny stores each client delay, measured/estimated UPS reserve, expected shutdown duration, and stage. These are dry-run timers only. Do not configure actual HA shutdown until cluster topology and outage tests have been verified. Battery tests are manual records, not electrical commands. Release checking and links are in the panel; actual LXC update remains an explicit root action.
