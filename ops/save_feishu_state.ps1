param(
    [string]$StatePath = ""
)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$PSDefaultParameterValues['Out-File:Encoding'] = 'utf8'

if ([string]::IsNullOrWhiteSpace($StatePath)) {
    $StatePath = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")).Path ".playwright\auth\feishu-state.json"
}

$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $env:USERPROFILE ".cache\ms-playwright"

$stateDir = Split-Path -Parent $StatePath
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null

$saveArgs = @(
    "--yes",
    "--package", "@playwright/cli",
    "playwright-cli",
    "state-save",
    $StatePath
)

& npx @saveArgs
