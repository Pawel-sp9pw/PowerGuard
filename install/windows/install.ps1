# Run in elevated PowerShell. Requires Python 3 and Git already installed.
param([string]$Ref="main",[string]$Bind="127.0.0.1",[switch]$Simulate)
$ErrorActionPreference="Stop"
$root=Join-Path $env:ProgramData "PowerGuard"
$code=Join-Path $root "code"
$python=(Get-Command python.exe).Source
New-Item -ItemType Directory -Force $root | Out-Null
if (!(Test-Path $code)) {
    git clone https://github.com/Pawel-sp9pw/PowerGuard.git $code
    if ($LASTEXITCODE -ne 0) { throw "Clone failed" }
}
git -C $code fetch --tags origin
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
git -C $code checkout --detach $Ref
if ($LASTEXITCODE -ne 0) { throw "Checkout failed" }
$arguments='"'+(Join-Path $code "powerguard.py")+'" --data "'+(Join-Path $root "data")+'" --bind '+$Bind
if ($Simulate) { $arguments+=" --simulate" }
$action=New-ScheduledTaskAction -Execute $python -Argument $arguments
$trigger=New-ScheduledTaskTrigger -AtStartup
$settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName PowerGuard -Action $action -Trigger $trigger -Settings $settings -User SYSTEM -RunLevel Highest -Force | Out-Null
Start-ScheduledTask -TaskName PowerGuard
