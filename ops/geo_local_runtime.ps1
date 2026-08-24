[CmdletBinding()]
param(
    [ValidateSet("check", "start")]
    [string]$Action = "check",
    [string]$RepoRoot = "",
    [string]$WorkflowPath = "",
    [string]$PythonExe,
    [switch]$OpenN8nApp,
    [switch]$ImportWorkflow,
    [switch]$StartPublishBridge,
    [switch]$ListAfterImport
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}
if ([string]::IsNullOrWhiteSpace($WorkflowPath)) {
    $WorkflowPath = Join-Path $RepoRoot "n8n\geo_local_step_orchestrator_v8.workflow.json"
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

function Write-Section {
    param([string]$Message)
    Write-Host ""
    Write-Host "=== $Message ===" -ForegroundColor Cyan
}

function Invoke-ChildPowerShell {
    param(
        [string]$ScriptPath,
        [string[]]$Arguments
    )

    if (-not (Test-Path -LiteralPath $ScriptPath)) {
        throw "Script not found: $ScriptPath"
    }

    & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File $ScriptPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Child script failed: $ScriptPath (exit=$LASTEXITCODE)"
    }
}

$stackScript = Join-Path $RepoRoot "ops\geo_local_stack.ps1"
$apiScript = Join-Path $RepoRoot "ops\geo_local_api.ps1"
$bridgeScript = Join-Path $RepoRoot "ops\geo_publish_bridge.ps1"
$importScript = Join-Path $RepoRoot "ops\import_n8n_workflow.ps1"

$stackArgs = @("-Action", $Action)
if ($PythonExe) {
    $stackArgs += @("-PythonExe", $PythonExe)
}
if ($OpenN8nApp) {
    $stackArgs += "-OpenN8nApp"
}

Write-Section "Base stack"
Invoke-ChildPowerShell -ScriptPath $stackScript -Arguments $stackArgs

Write-Section "Local API"
$apiArgs = @("-Action", $Action)
if ($PythonExe) {
    $apiArgs += @("-PythonExe", $PythonExe)
}
Invoke-ChildPowerShell -ScriptPath $apiScript -Arguments $apiArgs

if ($StartPublishBridge) {
    Write-Section "Publish bridge"
    $bridgeArgs = @("-Action", $Action)
    if ($PythonExe) {
        $bridgeArgs += @("-PythonExe", $PythonExe)
    }
    Invoke-ChildPowerShell -ScriptPath $bridgeScript -Arguments $bridgeArgs
}

if ($ImportWorkflow) {
    Write-Section "n8n workflow"
    $importArgs = @("-Action", "import", "-WorkflowPath", $WorkflowPath)
    if ($ListAfterImport) {
        $importArgs += "-ListAfterImport"
    }
    Invoke-ChildPowerShell -ScriptPath $importScript -Arguments $importArgs
}

Write-Host ""
Write-Host "[OK] Full local GEO runtime is ready" -ForegroundColor Green
