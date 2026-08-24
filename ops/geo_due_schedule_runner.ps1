[CmdletBinding()]
param(
    [ValidateSet("check", "start", "serve")]
    [string]$Action = "check",
    [string]$RepoRoot = "",
    [string]$BindHost = "127.0.0.1",
    [string]$PythonExe,
    [string]$DbPath,
    [string]$ProjectId = "",
    [int]$Limit = 12,
    [int]$IntervalSeconds = 300,
    [int]$MaxRuns = 1,
    [switch]$RunImmediately,
    [switch]$DryRun,
    [switch]$PrintEachRun,
    [string]$OutputDir,
    [string]$ForceFailAction = "",
    [string]$Output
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

function Get-PythonRuntime {
    param(
        [string]$RepoRoot,
        [string]$PythonExe
    )

    if ($PythonExe -and (Test-Path -LiteralPath $PythonExe)) {
        return $PythonExe
    }

    $venvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $venvPython) {
        return $venvPython
    }

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        return $pythonCommand.Source
    }

    throw "Python runtime not found"
}

$python = Get-PythonRuntime -RepoRoot $RepoRoot -PythonExe $PythonExe

switch ($Action) {
    "check" {
        Write-Host "[OK] GEO due schedule runner is ready." -ForegroundColor Green
        exit 0
    }
    "start" {
        $repoLiteral = $RepoRoot.Replace("'", "''")
        $pythonLiteral = $python.Replace("'", "''")
        $args = @(
            "-NoLogo",
            "-NoProfile",
            "-Command",
            @"
$utf8NoBom = [System.Text.UTF8Encoding]::new(`$false)
[Console]::InputEncoding = `$utf8NoBom
[Console]::OutputEncoding = `$utf8NoBom
`$OutputEncoding = `$utf8NoBom
`$env:PYTHONUTF8 = '1'
`$env:PYTHONIOENCODING = 'utf-8'
Set-Location -LiteralPath '$repoLiteral'
& '$pythonLiteral' -X utf8 -m geo_mvp.cli serve-due-schedule-runner $(if ($DbPath) { "--db-path `"$DbPath`"" }) $(if ($ProjectId) { "--project-id `"$ProjectId`"" }) --limit $Limit --interval-seconds $IntervalSeconds --max-runs $MaxRuns $(if ($RunImmediately) { "--run-immediately" }) $(if ($DryRun) { "--dry-run" }) $(if ($PrintEachRun) { "--print-each-run" }) $(if ($OutputDir) { "--output-dir `"$OutputDir`"" }) $(if ($ForceFailAction) { "--force-fail-action `"$ForceFailAction`"" }) $(if ($Output) { "--output `"$Output`"" })
"@
        )
        Start-Process -FilePath "powershell.exe" -WindowStyle Hidden -WorkingDirectory $RepoRoot -ArgumentList $args | Out-Null
        Write-Host "[OK] GEO due schedule runner started." -ForegroundColor Green
        exit 0
    }
    "serve" {
        Set-Location -LiteralPath $RepoRoot
        $cliArgs = @("-m", "geo_mvp.cli", "serve-due-schedule-runner")
        if ($DbPath) { $cliArgs += @("--db-path", $DbPath) }
        if ($ProjectId) { $cliArgs += @("--project-id", $ProjectId) }
        $cliArgs += @("--limit", $Limit.ToString())
        $cliArgs += @("--interval-seconds", $IntervalSeconds.ToString())
        $cliArgs += @("--max-runs", $MaxRuns.ToString())
        if ($RunImmediately) { $cliArgs += "--run-immediately" }
        if ($DryRun) { $cliArgs += "--dry-run" }
        if ($PrintEachRun) { $cliArgs += "--print-each-run" }
        if ($OutputDir) { $cliArgs += @("--output-dir", $OutputDir) }
        if ($ForceFailAction) { $cliArgs += @("--force-fail-action", $ForceFailAction) }
        if ($Output) { $cliArgs += @("--output", $Output) }
        & $python -X utf8 @cliArgs
        exit $LASTEXITCODE
    }
}
