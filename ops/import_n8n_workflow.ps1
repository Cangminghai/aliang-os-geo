[CmdletBinding()]
param(
    [ValidateSet("import", "list")]
    [string]$Action = "import",
    [string]$WorkflowPath = "",
    [string]$N8nRoot = "F:\APP\N8N",
    [string]$N8nUserFolder = "F:\APP\N8N\data",
    [switch]$ListAfterImport
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($WorkflowPath)) {
    $WorkflowPath = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")).Path "n8n\geo_local_step_orchestrator_v8.workflow.json"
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
$env:N8N_USER_FOLDER = $N8nUserFolder

function Test-RequiredPath {
    param(
        [string]$Path,
        [string]$Label
    )

    if (-not (Test-Path -LiteralPath $Path)) {
        throw "$Label not found: $Path"
    }
}

function Invoke-N8nCli {
    param(
        [string[]]$Arguments
    )

    $n8nCmd = Join-Path $N8nRoot "n8n.cmd"
    Test-RequiredPath -Path $n8nCmd -Label "n8n.cmd"
    & $n8nCmd @Arguments
}

switch ($Action) {
    "import" {
        Test-RequiredPath -Path $WorkflowPath -Label "workflow file"
        Write-Host "[..] Import workflow: $WorkflowPath" -ForegroundColor Cyan
        Invoke-N8nCli -Arguments @("import:workflow", "--input=$WorkflowPath")
        Write-Host "[OK] Workflow import completed" -ForegroundColor Green
        if ($ListAfterImport) {
            Write-Host "[..] Current workflow list" -ForegroundColor Cyan
            Invoke-N8nCli -Arguments @("list:workflow")
        }
    }
    "list" {
        Write-Host "[..] Current workflow list" -ForegroundColor Cyan
        Invoke-N8nCli -Arguments @("list:workflow")
    }
}
