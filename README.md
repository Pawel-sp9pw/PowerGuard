# PowerGuard — v0.1.0-alpha.1

Experimental cross-platform monitoring foundation. **No automatic shutdown, no HA orchestration, no direct USB driver yet.** A reference UPS is not a measurement of other batteries. Requires an external compatible NUT server; simulator only reports synthetic online status.

## Windows
Install Python 3 system-wide and Git, clone this repository as administrator, then run:
```powershell
.\install\windows\install.ps1 -Ref main -Simulate
```
For a running local NUT server exposing UPS name lupus, omit -Simulate. Runs at boot as a scheduled task (not native Windows service). Use a trusted system-wide Python installation and ensure ProgramData PowerGuard is writable only by administrators/SYSTEM before running. Update explicitly with `update.ps1 -Ref <commit-or-tag>`. The update does not verify signatures or health automatically.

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
