# PowerGuard client pairing. Run in an elevated PowerShell.
$ErrorActionPreference = 'Stop'
$server = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__SERVER_B64__'))
$id = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__ID_B64__'))
$cert = [Convert]::FromBase64String('__CERT_B64__')
$sha = [Security.Cryptography.SHA256]::Create()
$fingerprint = ([BitConverter]::ToString($sha.ComputeHash($cert))).Replace('-','').ToLowerInvariant()
Write-Host "Server: $server"
Write-Host "Client: $id"
Write-Host "SHA256 of server certificate file: $fingerprint"
Write-Host "Compare this with the certificate hash from the trusted server console."
if ((Read-Host "Confirmed? Type YES") -cne 'YES') { throw 'Certificate not confirmed' }
$profilePath = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\S-1-5-19').ProfileImagePath
$directory = Join-Path ([Environment]::ExpandEnvironmentVariables($profilePath)) 'AppData\Local\PowerGuard\service'
if (!(Test-Path $directory)) { throw 'Install and start PowerGuard service first.' }
$service = Get-Service PowerGuard -ErrorAction Stop
if ($service.Status -ne 'Running') { throw 'Start PowerGuard service first.' }
$secure = Read-Host 'Client token' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    [IO.File]::WriteAllBytes((Join-Path $directory 'central-ca.pem'),$cert)
    $cfg = @{server=$server;id=$id;token=$token;ca_file='central-ca.pem'}
    $cfg | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $directory 'central-agent.json') -Encoding UTF8
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}
Write-Host 'Checking actual delivery through the service...'
for ($i=0; $i -lt 12; $i++) {
    Start-Sleep -Seconds 2
    try {
        $s = Invoke-RestMethod 'http://127.0.0.1:8080/api/v1/status' -TimeoutSec 3
        if ($s.forwarding.ok -eq $true -and $s.forwarding.server -eq $server -and $s.forwarding.id -eq $id) {
            Write-Host 'Central server accepted telemetry.' -ForegroundColor Green
            exit 0
        }
        if ($s.forwarding.error) { Write-Host $s.forwarding.error }
    } catch { Write-Host 'Local service status unavailable.' }
}
throw 'Configuration saved, but central server has not confirmed receipt. Check local diagnostics.'
