# PowerGuard — v0.1.0-alpha.9

Experimental cross-platform monitoring foundation. **No automatic shutdown or HA orchestration yet.** A reference UPS is not a measurement of other batteries. Windows defaults to experimental native USB MegaTec Q1; Linux defaults to NUT. Simulator only reports synthetic online status.

## Windows x64 MSI
Download the new MSI and SHA256SUMS.txt from [Releases](https://github.com/Pawel-sp9pw/PowerGuard/releases). Verify SHA-256. Close any previously launched PowerGuard console and stop the old scheduled task if you installed from source. Install as administrator. The MSI registers **PowerGuard** as a native auto-start Windows service and starts it immediately. Open http://127.0.0.1:8080 or use the Start menu shortcut (opens the browser). No separate Python or Git required. Check the service with `Get-Service PowerGuard`. The service runs under the restricted LocalService account; its history and rotating log are stored under that account's LocalAppData\PowerGuard\service (normally C:\Windows\ServiceProfiles\LocalService\AppData\Local\PowerGuard\service). Old manually collected history remains in the interactive user's LocalAppData and is not automatically migrated. Future MSI upgrades retain the service history. For interactive diagnostics, stop the service first from an elevated PowerShell. MSI is unsigned; USB compatibility depends on the device and its permissions.

## USB diagnostics (Windows)
Stop UPSilon 2000, including its background monitoring service, before starting PowerGuard. Stop the PowerGuard service before opening the same USB device manually, then restart it after diagnostics. Do not remove the Windows USB driver.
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

## Central PiMox / Proxmox ARM64 LXC
See [central installation and agent pairing](docs/central-pimox.md). Central mode is HTTPS with local credentials; Windows remains a USB sensor and local fallback dashboard. No remote control yet.

## Client management
Central dashboard includes Klienci: add, rotate token, remove, download public certificate and a per-client pairing script. Existing CLI-registered clients are retained. The script contains the certificate, server address and ID but never the secret token. Verify certificate hash with the trusted server console. Local Windows status and diagnostics show forwarding results. No shutdown controls yet.

## Monitoring
Polish responsive dashboard with live metrics, light/dark theme, selectable 1h–30d charts, min/mean/max, sampled state transitions, CSV export and diagnostics. Missing readings are not fabricated; raw zero temperature from the USB provider is treated as unavailable. Historical statistics exclude simulated and unknown readings. Export covers the selected time range; no credentials or control commands.

Open http://127.0.0.1:8080 on the server. JSON status at /api/v1/status and recent history at /api/v1/history. SQLite retains 30 days; endpoint returns up to 720 samples. Default bind is loopback intentionally. For remote agents use a separately configured authenticated TLS reverse proxy, or trusted VPN with network ACLs; do not expose the unauthenticated HTTP server publicly.

Proxmox agent: see central installation guide. Heartbeat-only service; unknown, stale and synthetic readings are never treated as real power events.

## Tests
`python3 -m unittest discover -s tests`

No credentials belong in this repository. Hardware, installers and recovery behavior must be validated before production use.

Alpha.8: Windows graphical pairing, client-specific dry-run power plans, persisted rehearsal countdown, manual battery test records, browser notifications and GitHub release checks. No actual shutdown, no automatic electrical tests, no privileged web updater.

Alpha.9: supervised UPS discharge tests from the central panel. Manual transfer only on MEC/Fabula: NUT's Fabula transport does not document battery-test commands. Never scan USB descriptors. Use a noncritical load, preserve protective earth, remain at the equipment, restore mains when prompted or earlier. Stop prompts cannot physically restore power. Test duration is a measured lower bound; a historical estimate and relative runtime indicator require comparable endpoints and loads. Not battery capacity or SOH. No automatic shutdown.
