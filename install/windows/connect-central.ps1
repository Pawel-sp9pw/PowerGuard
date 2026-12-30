# Run in elevated PowerShell. No credentials stored in Git.
param(
 [Parameter(Mandatory=$true)][string]$Server,
 [Parameter(Mandatory=$true)][string]$Certificate,
 [string]$Id="windows-ups"
)
$ErrorActionPreference="Stop"
$uri=[Uri]$Server
if ($uri.Scheme -ne "https" -or $uri.AbsolutePath -ne "/" -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) { throw "Use an HTTPS origin" }
$profilePath=(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\S-1-5-19').ProfileImagePath
$directory=Join-Path ([Environment]::ExpandEnvironmentVariables($profilePath)) 'AppData\Local\PowerGuard\service'
if (!(Test-Path $directory)) { throw "Install and start PowerGuard service first" }
$secure=Read-Host "Agent token" -AsSecureString
$ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
 $token=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
 Copy-Item -LiteralPath $Certificate -Destination (Join-Path $directory "central-ca.pem") -Force
 $cfg=@{server=$Server;id=$Id;token=$token;ca_file="central-ca.pem"}
 $cfg | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $directory "central-agent.json") -Encoding UTF8
} finally {
 [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}
Write-Host "Configured. PowerGuard retries telemetry automatically; check central dashboard."
