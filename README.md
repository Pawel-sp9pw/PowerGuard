# PowerGuard — v0.1.0-alpha.3

Experimental cross-platform monitoring foundation. **No automatic shutdown or HA orchestration yet.** A reference UPS is not a measurement of other batteries. Windows defaults to experimental native USB MegaTec Q1; Linux defaults to NUT. Simulator only reports synthetic online status.

## Windows x64 MSI
Download the MSI and SHA256SUMS.txt from [Releases](https://github.com/Pawel-sp9pw/PowerGuard/releases). Verify SHA-256, then install. No separate Python or Git required. Launch PowerGuard from the Start menu; leave its console running and open http://127.0.0.1:8080. Default data: `%LOCALAPPDATA%\\PowerGuard\\data`. For simulation run `& "$env:ProgramFiles\\PowerGuard\\PowerGuard.exe" --simulate` in PowerShell instead. Close the console before installing a newer MSI; the per-user history remains. This unsigned alpha MSI is manual-start only, not a Windows service or automatic updater. HIDAPI is bundled; no separate NUT server required for supported USB devices. Do not run simultaneously with the legacy scheduled-task installation.

## USB diagnostics (Windows)
Stop UPSilon 2000, including its background monitoring service, before starting PowerGuard. Do not remove the Windows USB driver.
From PowerShell:
```powershell
& "$env:ProgramFiles\PowerGuard\PowerGuard.exe" --list-usb
& "$env:ProgramFiles\PowerGuard\PowerGuard.exe" --source usb
```
For a MEC device with missing manufacturer/product strings, use `--usb-id 0001:0000` only after confirming the ID is that of your UPS. Supported experimental transports: MEC/Fabula/Krauler descriptor query (0001:0000, MEC0003), Cypress 0665:5161. Other USB protocols, including HID Power Device Class, are not implemented. No physical Lupus 700 has been tested. HID enumeration on Windows and valid Q1 parsing are tested in CI; some hardware may require a different USB transport or driver. No test or load-control commands are sent. Battery voltage and temperature are reported raw (some hardware scales differently or lacks a sensor). Battery charge and runtime are not inferred. Read-only data from this one UPS does not represent other UPS units.

Protocol references: [NUT driver](https://github.com/networkupstools/nut/blob/master/drivers/nutdrv_qx.c), [HIDAPI documentation](https://trezor.github.io/cython-hidapi/api.html).

## Windows (alternative source installation)
Install Python 3 system-wide and Git, clone this repository as administrator, then run:
```powershell
.\install\windows\install.ps1 -Ref main -Simulate
```
For USB source installation install hidapi==0.15.0 system-wide first, then omit -Simulate. For NUT use the CLI option --source nut. Runs at boot as a scheduled task (not native Windows service). Use a trusted system-wide Python installation and ensure ProgramData PowerGuard is writable only by administrators/SYSTEM before running. Update explicitly with `update.ps1 -Ref <commit-or-tag>`. The update does not verify signatures or health automatically.

## Proxmox LXC
On the host, clone this repository and run:
```bash
bash install/lxc/create.sh CTID TEMPLATE STORAGE BRIDGE
```
Replace all arguments with existing resources. Creates an unprivileged Debian LXC with DHCP. Alternatively run install/lxc/install.sh inside an existing Debian container. Update within LXC: `bash /opt/powerguard/install/lxc/update.sh <commit-or-tag>`.

## Monitoring
Open http://127.0.0.1:8080 on the server. JSON status at /api/v1/status and recent history at /api/v1/history. SQLite retains 30 days; endpoint returns up to 720 samples. Default bind is loopback intentionally. For remote agents use a separately configured authenticated TLS reverse proxy, or trusted VPN with network ACLs; do not expose the unauthenticated HTTP server publicly.

Proxmox agent: `python3 agents/proxmox/agent.py --server https://YOUR-SERVER`. Read-only console agent, no service installation yet. Unknown, stale and synthetic readings are never treated as real power events.

## Tests
`python3 -m unittest discover -s tests`

No credentials belong in this repository. Hardware, installers and recovery behavior must be validated before production use.
