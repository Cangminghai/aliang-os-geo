[CmdletBinding()]
param(
    [string]$RepoRoot = "",
    [switch]$OpenBrowser,
    [switch]$NoBrowser,
    [switch]$NoPublishBridge
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = $utf8NoBom
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom
$PSDefaultParameterValues["Out-File:Encoding"] = "utf8"
$PSDefaultParameterValues["Set-Content:Encoding"] = "utf8"
$PSDefaultParameterValues["Add-Content:Encoding"] = "utf8"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$runtimeScript = Join-Path $RepoRoot "ops\geo_local_runtime.ps1"
if (-not (Test-Path -LiteralPath $runtimeScript)) {
    throw "Runtime script not found: $runtimeScript"
}

$runtimeArgs = @(
    "-Action", "start",
    "-RepoRoot", $RepoRoot,
    "-ImportWorkflow",
    "-ListAfterImport"
)

if (-not $NoPublishBridge) {
    $runtimeArgs += "-StartPublishBridge"
}

& powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File $runtimeScript @runtimeArgs
if ($LASTEXITCODE -ne 0) {
    throw "GEO MVP start failed, exit code: $LASTEXITCODE"
}

$appUrl = "http://127.0.0.1:8789/app"
if ($OpenBrowser -and -not $NoBrowser) {
    Start-Process $appUrl | Out-Null
}

Write-Host ""
Write-Host "[OK] GEO MVP started: $appUrl" -ForegroundColor Green
