param([Parameter(Mandatory=$true)][string]$Ref)
$ErrorActionPreference="Stop"
$code=Join-Path $env:ProgramData "PowerGuard\code"
git -C $code fetch --tags origin
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
$old=git -C $code rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw "Cannot resolve installed revision" }
Stop-ScheduledTask -TaskName PowerGuard
try {
    git -C $code checkout --detach $Ref
    if ($LASTEXITCODE -ne 0) { throw "Checkout failed" }
} catch {
    git -C $code checkout --detach $old
    throw
} finally {
    Start-ScheduledTask -TaskName PowerGuard
}
