[CmdletBinding()]
param(
    [ValidateSet("check", "start", "serve")]
    [string]$Action = "check",
    [string]$RepoRoot = "",
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8807,
    [string]$PythonExe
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

function Invoke-HealthCheck {
    param(
        [string]$TargetHost,
        [int]$TargetPort
    )

    $url = "http://${TargetHost}:$TargetPort/health"
    try {
        return Invoke-RestMethod -Uri $url -Method Get -TimeoutSec 5
    } catch {
        return $null
    }
}

function Wait-Health {
    param(
        [string]$TargetHost,
        [int]$TargetPort,
        [int]$TimeoutSeconds = 20
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $health = Invoke-HealthCheck -TargetHost $TargetHost -TargetPort $TargetPort
        if ($health -and $health.ok) {
            return $health
        }
        Start-Sleep -Milliseconds 500
    } until ((Get-Date) -ge $deadline)

    return $null
}

$python = Get-PythonRuntime -RepoRoot $RepoRoot -PythonExe $PythonExe

switch ($Action) {
    "check" {
        $health = Invoke-HealthCheck -TargetHost $BindHost -TargetPort $Port
        if ($health -and $health.ok) {
            Write-Host "[OK] GEO publish vendor simulator is ready at http://${BindHost}:$Port/health" -ForegroundColor Green
            $health | ConvertTo-Json -Depth 8
            exit 0
        }
        Write-Host "[!!] GEO publish vendor simulator is not responding at http://${BindHost}:$Port/health" -ForegroundColor Red
        exit 1
    }
    "start" {
        $existing = Invoke-HealthCheck -TargetHost $BindHost -TargetPort $Port
        if ($existing -and $existing.ok) {
            Write-Host "[OK] GEO publish vendor simulator already running at http://${BindHost}:$Port/health" -ForegroundColor Green
            $existing | ConvertTo-Json -Depth 8
            exit 0
        }

        $repoLiteral = $RepoRoot.Replace("'", "''")
        $pythonLiteral = $python.Replace("'", "''")
        $command = @"
$utf8NoBom = [System.Text.UTF8Encoding]::new(`$false)
[Console]::InputEncoding = `$utf8NoBom
[Console]::OutputEncoding = `$utf8NoBom
`$OutputEncoding = `$utf8NoBom
`$env:PYTHONUTF8 = '1'
`$env:PYTHONIOENCODING = 'utf-8'
Set-Location -LiteralPath '$repoLiteral'
& '$pythonLiteral' -X utf8 -m geo_mvp.cli serve-publish-vendor-simulator --host $BindHost --port $Port
"@
        Start-Process -FilePath "powershell.exe" -WindowStyle Hidden -WorkingDirectory $RepoRoot -ArgumentList @("-NoLogo", "-NoProfile", "-Command", $command) | Out-Null

        $health = Wait-Health -TargetHost $BindHost -TargetPort $Port
        if (-not $health) {
            Write-Host "[!!] GEO publish vendor simulator failed to start on http://${BindHost}:$Port/health" -ForegroundColor Red
            exit 1
        }

        Write-Host "[OK] GEO publish vendor simulator started at http://${BindHost}:$Port/health" -ForegroundColor Green
        $health | ConvertTo-Json -Depth 8
        exit 0
    }
    "serve" {
        Set-Location -LiteralPath $RepoRoot
        & $python -X utf8 -m geo_mvp.cli serve-publish-vendor-simulator --host $BindHost --port $Port
        exit $LASTEXITCODE
    }
}
