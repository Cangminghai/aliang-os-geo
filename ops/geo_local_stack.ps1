[CmdletBinding()]
param(
    [ValidateSet('check', 'start', 'python-smoke', 'python-shell')]
    [string]$Action = 'check',
    [string]$OllamaRoot = 'F:\APP\ai\ollama',
    [string]$N8nRoot = 'F:\APP\N8N',
    [string]$RepoRoot = '',
    [string]$OllamaHost = '127.0.0.1',
    [int]$OllamaPort = 11434,
    [string]$N8nHost = '127.0.0.1',
    [int]$N8nPort = 5678,
    [int]$StartupTimeoutSeconds = 20,
    [string]$PythonExe,
    [switch]$SkipPythonSmoke,
    [switch]$OpenN8nApp
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
}

$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = $utf8NoBom
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom
$PSDefaultParameterValues['Out-File:Encoding'] = 'utf8'
$PSDefaultParameterValues['Set-Content:Encoding'] = 'utf8'
$PSDefaultParameterValues['Add-Content:Encoding'] = 'utf8'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

function Write-Section {
    param([string]$Message)
    Write-Host ''
    Write-Host "=== $Message ===" -ForegroundColor Cyan
}

function Write-Step {
    param([string]$Message)
    Write-Host "[..] $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Write-Host "[OK] $Message" -ForegroundColor Green
}

function Write-Fail {
    param([string]$Message)
    Write-Host "[!!] $Message" -ForegroundColor Red
}

function Resolve-FriendlyPath {
    param([string]$Path)

    if ([string]::IsNullOrWhiteSpace($Path)) {
        return $null
    }

    try {
        return (Resolve-Path -LiteralPath $Path).Path
    } catch {
        return $Path
    }
}

function Test-TcpPort {
    param(
        [string]$TargetHost,
        [int]$Port,
        [int]$TimeoutMilliseconds = 1000
    )

    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $connectTask = $client.ConnectAsync($TargetHost, $Port)
        if (-not $connectTask.Wait($TimeoutMilliseconds)) {
            return $false
        }
        return $client.Connected
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function Wait-TcpPort {
    param(
        [string]$TargetHost,
        [int]$Port,
        [int]$TimeoutSeconds,
        [string]$Label
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        if (Test-TcpPort -TargetHost $TargetHost -Port $Port) {
            Write-Ok "$Label 已监听 ${TargetHost}:$Port"
            return $true
        }
        Start-Sleep -Milliseconds 500
    } until ((Get-Date) -ge $deadline)

    Write-Fail "$Label 未在 $TimeoutSeconds 秒内监听 ${TargetHost}:$Port"
    return $false
}

function Test-RequiredPath {
    param(
        [string]$Path,
        [string]$Label
    )

    if (Test-Path -LiteralPath $Path) {
        Write-Ok "${Label}: $(Resolve-FriendlyPath -Path $Path)"
        return $true
    }

    Write-Fail "$Label 缺失: $Path"
    return $false
}

function Get-PythonRuntime {
    param(
        [string]$RepoRoot,
        [string]$PythonExe
    )

    $candidates = @()
    if ($PythonExe) {
        $candidates += [PSCustomObject]@{
            Label    = '参数指定 Python'
            FilePath = $PythonExe
            BaseArgs = @()
        }
    }

    $candidates += @(
        [PSCustomObject]@{
            Label    = '仓库 .venv'
            FilePath = Join-Path $RepoRoot '.venv\Scripts\python.exe'
            BaseArgs = @()
        },
        [PSCustomObject]@{
            Label    = '仓库 venv'
            FilePath = Join-Path $RepoRoot 'venv\Scripts\python.exe'
            BaseArgs = @()
        },
        [PSCustomObject]@{
            Label    = '仓库 .venv312'
            FilePath = Join-Path $RepoRoot '.venv312\Scripts\python.exe'
            BaseArgs = @()
        },
        [PSCustomObject]@{
            Label    = '仓库 .venv311'
            FilePath = Join-Path $RepoRoot '.venv311\Scripts\python.exe'
            BaseArgs = @()
        }
    )

    foreach ($candidate in $candidates) {
        if ($candidate.FilePath -and (Test-Path -LiteralPath $candidate.FilePath)) {
            return [PSCustomObject]@{
                Label    = $candidate.Label
                FilePath = (Resolve-Path -LiteralPath $candidate.FilePath).Path
                BaseArgs = $candidate.BaseArgs
            }
        }
    }

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        return [PSCustomObject]@{
            Label    = 'PATH 中的 python'
            FilePath = $pythonCommand.Source
            BaseArgs = @()
        }
    }

    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        return [PSCustomObject]@{
            Label    = 'PATH 中的 py -3'
            FilePath = $pyLauncher.Source
            BaseArgs = @('-3')
        }
    }

    return $null
}

function Invoke-PythonNative {
    param(
        [psobject]$Runtime,
        [string[]]$Arguments,
        [string]$WorkingDirectory
    )

    Push-Location -LiteralPath $WorkingDirectory
    try {
        $output = & $Runtime.FilePath @($Runtime.BaseArgs + $Arguments) 2>&1
        $exitCode = if ($null -ne $LASTEXITCODE) { $LASTEXITCODE } else { 0 }
        return [PSCustomObject]@{
            ExitCode = $exitCode
            Output   = @($output)
        }
    } finally {
        Pop-Location
    }
}

function Get-PythonVersionInfo {
    param(
        [psobject]$Runtime,
        [string]$RepoRoot
    )

    $probe = Invoke-PythonNative `
        -Runtime $Runtime `
        -WorkingDirectory $RepoRoot `
        -Arguments @(
            '-c',
            "import json, sys; print(json.dumps({'version': sys.version.split()[0], 'executable': sys.executable}, ensure_ascii=False))"
        )

    if ($probe.ExitCode -ne 0 -or $probe.Output.Count -eq 0) {
        return $null
    }

    try {
        return ($probe.Output | Select-Object -Last 1 | ConvertFrom-Json)
    } catch {
        return $null
    }
}

function Invoke-PythonSmoke {
    param(
        [psobject]$Runtime,
        [string]$RepoRoot
    )

    Write-Step "执行 Python 冒烟检查: $($Runtime.FilePath) -m geo_mvp.cli --help"
    $result = Invoke-PythonNative `
        -Runtime $Runtime `
        -WorkingDirectory $RepoRoot `
        -Arguments @('-m', 'geo_mvp.cli', '--help')

    if ($result.ExitCode -eq 0) {
        $headline = ($result.Output | Select-Object -First 1)
        if ([string]::IsNullOrWhiteSpace($headline)) {
            Write-Ok 'Python CLI 冒烟检查通过'
        } else {
            Write-Ok "Python CLI 冒烟检查通过: $headline"
        }
        return $true
    }

    Write-Fail "Python CLI 冒烟检查失败，退出码 $($result.ExitCode)"
    if ($result.Output.Count -gt 0) {
        $result.Output | ForEach-Object { Write-Host $_ }
    }
    return $false
}

function Start-ExternalCommand {
    param(
        [string]$FilePath,
        [string]$WorkingDirectory
    )

    if (-not (Test-Path -LiteralPath $FilePath)) {
        throw "启动脚本不存在: $FilePath"
    }

    Start-Process -FilePath $FilePath -WorkingDirectory $WorkingDirectory | Out-Null
}

function Open-N8nAppWindow {
    param(
        [string]$N8nRoot,
        [string]$N8nUrl
    )

    $startCmd = Join-Path $N8nRoot 'Start-N8N.cmd'
    if (Test-Path -LiteralPath $startCmd) {
        Start-ExternalCommand -FilePath $startCmd -WorkingDirectory $N8nRoot
        Write-Ok "已请求打开 n8n 窗口: $N8nUrl"
        return
    }

    Start-Process -FilePath $N8nUrl | Out-Null
    Write-Ok "已请求打开 n8n 地址: $N8nUrl"
}

function Get-ComponentState {
    param(
        [string]$RepoRoot,
        [string]$OllamaRoot,
        [string]$N8nRoot,
        [string]$OllamaHost,
        [int]$OllamaPort,
        [string]$N8nHost,
        [int]$N8nPort,
        [string]$PythonExe
    )

    $runtime = Get-PythonRuntime -RepoRoot $RepoRoot -PythonExe $PythonExe

    return [PSCustomObject]@{
        RepoRoot            = Resolve-FriendlyPath -Path $RepoRoot
        OllamaRoot          = Resolve-FriendlyPath -Path $OllamaRoot
        N8nRoot             = Resolve-FriendlyPath -Path $N8nRoot
        OllamaExe           = Join-Path $OllamaRoot 'ollama.exe'
        OllamaStartCmd      = Join-Path $OllamaRoot 'Start-Ollama.cmd'
        OllamaModels        = Join-Path $OllamaRoot 'models'
        N8nRunCmd           = Join-Path $N8nRoot 'Run-N8N.cmd'
        N8nStartCmd         = Join-Path $N8nRoot 'Start-N8N.cmd'
        N8nDataDir          = Join-Path $N8nRoot 'data'
        RequirementsPath    = Join-Path $RepoRoot 'requirements.txt'
        GeoCliPath          = Join-Path $RepoRoot 'geo_mvp\cli.py'
        OllamaUrl           = "http://${OllamaHost}:$OllamaPort"
        N8nUrl              = "http://${N8nHost}:$N8nPort"
        OllamaListening     = Test-TcpPort -TargetHost $OllamaHost -Port $OllamaPort
        N8nListening        = Test-TcpPort -TargetHost $N8nHost -Port $N8nPort
        PythonRuntime       = $runtime
    }
}

function Invoke-Check {
    param(
        [psobject]$State,
        [switch]$RunPythonSmoke
    )

    $failures = New-Object System.Collections.Generic.List[string]

    Write-Section '路径与入口'
    if (-not (Test-RequiredPath -Path $State.RepoRoot -Label 'GEO 根目录')) {
        $failures.Add('缺少 GEO 根目录')
    }
    if (-not (Test-RequiredPath -Path $State.RequirementsPath -Label 'requirements.txt')) {
        $failures.Add('缺少 requirements.txt')
    }
    if (-not (Test-RequiredPath -Path $State.GeoCliPath -Label 'geo_mvp CLI')) {
        $failures.Add('缺少 geo_mvp CLI')
    }
    if (-not (Test-RequiredPath -Path $State.OllamaRoot -Label 'Ollama 根目录')) {
        $failures.Add('缺少 Ollama 根目录')
    }
    if (-not (Test-RequiredPath -Path $State.OllamaExe -Label 'ollama.exe')) {
        $failures.Add('缺少 ollama.exe')
    }
    if (-not (Test-RequiredPath -Path $State.OllamaStartCmd -Label 'Start-Ollama.cmd')) {
        $failures.Add('缺少 Start-Ollama.cmd')
    }
    if (-not (Test-RequiredPath -Path $State.OllamaModels -Label 'Ollama models 目录')) {
        $failures.Add('缺少 Ollama models 目录')
    }
    if (-not (Test-RequiredPath -Path $State.N8nRoot -Label 'n8n 根目录')) {
        $failures.Add('缺少 n8n 根目录')
    }
    if (-not (Test-RequiredPath -Path $State.N8nRunCmd -Label 'Run-N8N.cmd')) {
        $failures.Add('缺少 Run-N8N.cmd')
    }
    if (-not (Test-RequiredPath -Path $State.N8nStartCmd -Label 'Start-N8N.cmd')) {
        $failures.Add('缺少 Start-N8N.cmd')
    }
    if (-not (Test-RequiredPath -Path $State.N8nDataDir -Label 'n8n data 目录')) {
        $failures.Add('缺少 n8n data 目录')
    }

    Write-Section '服务状态'
    if ($State.OllamaListening) {
        Write-Ok "Ollama 已运行: $($State.OllamaUrl)"
    } else {
        Write-Fail "Ollama 未监听: $($State.OllamaUrl)"
        $failures.Add('Ollama 未运行')
    }

    if ($State.N8nListening) {
        Write-Ok "n8n 已运行: $($State.N8nUrl)"
    } else {
        Write-Fail "n8n 未监听: $($State.N8nUrl)"
        $failures.Add('n8n 未运行')
    }

    Write-Section 'Python'
    if ($State.PythonRuntime) {
        Write-Ok "Python 运行时: $($State.PythonRuntime.Label) -> $($State.PythonRuntime.FilePath)"
        $versionInfo = Get-PythonVersionInfo -Runtime $State.PythonRuntime -RepoRoot $State.RepoRoot
        if ($versionInfo) {
            Write-Ok "Python 版本: $($versionInfo.version)"
            Write-Ok "Python 可执行文件: $($versionInfo.executable)"
        } else {
            Write-Fail '无法获取 Python 版本信息'
            $failures.Add('无法获取 Python 版本信息')
        }

        if ($RunPythonSmoke) {
            if (-not (Invoke-PythonSmoke -Runtime $State.PythonRuntime -RepoRoot $State.RepoRoot)) {
                $failures.Add('Python 冒烟检查失败')
            }
        }
    } else {
        Write-Fail '未找到可用的 Python 运行时'
        $failures.Add('未找到可用 Python')
    }

    return [PSCustomObject]@{
        Success  = ($failures.Count -eq 0)
        Failures = @($failures)
    }
}

function Invoke-Start {
    param(
        [psobject]$State,
        [int]$StartupTimeoutSeconds,
        [switch]$RunPythonSmoke,
        [switch]$OpenN8nApp
    )

    $failures = New-Object System.Collections.Generic.List[string]

    Write-Section '启动 Ollama'
    if ($State.OllamaListening) {
        Write-Ok "Ollama 已在运行: $($State.OllamaUrl)"
    } else {
        Write-Step "启动 Ollama: $($State.OllamaStartCmd)"
        try {
            Start-ExternalCommand -FilePath $State.OllamaStartCmd -WorkingDirectory $State.OllamaRoot
            if (-not (Wait-TcpPort -TargetHost $OllamaHost -Port $OllamaPort -TimeoutSeconds $StartupTimeoutSeconds -Label 'Ollama')) {
                $failures.Add('Ollama 启动失败')
            }
        } catch {
            Write-Fail $_.Exception.Message
            $failures.Add('Ollama 启动异常')
        }
    }

    Write-Section '启动 n8n'
    if ($State.N8nListening) {
        Write-Ok "n8n 已在运行: $($State.N8nUrl)"
    } else {
        Write-Step "启动 n8n: $($State.N8nRunCmd)"
        try {
            Start-ExternalCommand -FilePath $State.N8nRunCmd -WorkingDirectory $State.N8nRoot
            if (-not (Wait-TcpPort -TargetHost $N8nHost -Port $N8nPort -TimeoutSeconds $StartupTimeoutSeconds -Label 'n8n')) {
                $failures.Add('n8n 启动失败')
            }
        } catch {
            Write-Fail $_.Exception.Message
            $failures.Add('n8n 启动异常')
        }
    }

    if ($OpenN8nApp -and -not $failures.Contains('n8n 启动失败') -and -not $failures.Contains('n8n 启动异常')) {
        try {
            Open-N8nAppWindow -N8nRoot $State.N8nRoot -N8nUrl $State.N8nUrl
        } catch {
            Write-Fail "打开 n8n 窗口失败: $($_.Exception.Message)"
            $failures.Add('n8n 窗口打开失败')
        }
    }

    Write-Section '检查 Python'
    if ($State.PythonRuntime) {
        Write-Ok "Python 运行时: $($State.PythonRuntime.FilePath)"
        if ($RunPythonSmoke) {
            if (-not (Invoke-PythonSmoke -Runtime $State.PythonRuntime -RepoRoot $State.RepoRoot)) {
                $failures.Add('Python 冒烟检查失败')
            }
        }
    } else {
        Write-Fail '未找到可用的 Python 运行时'
        $failures.Add('未找到可用 Python')
    }

    return [PSCustomObject]@{
        Success  = ($failures.Count -eq 0)
        Failures = @($failures)
    }
}

function Start-PythonShell {
    param(
        [psobject]$Runtime,
        [string]$RepoRoot
    )

    if (-not $Runtime) {
        throw '未找到可用的 Python 运行时，无法打开 Python Shell'
    }

    $repoLiteral = $RepoRoot.Replace("'", "''")
    $pythonLiteral = $Runtime.FilePath.Replace("'", "''")
    $baseArgsLiteral = ($Runtime.BaseArgs | ForEach-Object { "'{0}'" -f ($_.Replace("'", "''")) }) -join ', '

    $command = @"
$utf8NoBom = [System.Text.UTF8Encoding]::new(`$false)
[Console]::InputEncoding = `$utf8NoBom
[Console]::OutputEncoding = `$utf8NoBom
`$OutputEncoding = `$utf8NoBom
`$env:PYTHONUTF8 = '1'
`$env:PYTHONIOENCODING = 'utf-8'
Set-Location -LiteralPath '$repoLiteral'
`$pythonExe = '$pythonLiteral'
`$pythonBaseArgs = @($baseArgsLiteral)
Write-Host '当前目录: $repoLiteral'
Write-Host "Python: `$pythonExe $($Runtime.BaseArgs -join ' ')"
Write-Host '示例: & `$pythonExe @(`$pythonBaseArgs + @(''-m'', ''geo_mvp.cli'', ''--help''))'
"@

    Start-Process -FilePath 'powershell.exe' `
        -WorkingDirectory $RepoRoot `
        -ArgumentList @('-NoLogo', '-NoExit', '-Command', $command) | Out-Null
}

$state = Get-ComponentState `
    -RepoRoot $RepoRoot `
    -OllamaRoot $OllamaRoot `
    -N8nRoot $N8nRoot `
    -OllamaHost $OllamaHost `
    -OllamaPort $OllamaPort `
    -N8nHost $N8nHost `
    -N8nPort $N8nPort `
    -PythonExe $PythonExe

switch ($Action) {
    'check' {
        $result = Invoke-Check -State $state -RunPythonSmoke:(-not $SkipPythonSmoke)
        if (-not $result.Success) {
            Write-Section '检查结果'
            $result.Failures | ForEach-Object { Write-Fail $_ }
            exit 1
        }
        Write-Section '检查结果'
        Write-Ok '本地 GEO 栈检查通过'
        exit 0
    }
    'start' {
        $pathResult = Invoke-Check -State $state -RunPythonSmoke:$false
        if ($pathResult.Failures -contains '缺少 GEO 根目录' -or $pathResult.Failures -contains '缺少 Ollama 根目录' -or $pathResult.Failures -contains '缺少 n8n 根目录') {
            Write-Section '启动结果'
            Write-Fail '关键路径不完整，已停止启动'
            exit 1
        }

        $startResult = Invoke-Start `
            -State $state `
            -StartupTimeoutSeconds $StartupTimeoutSeconds `
            -RunPythonSmoke:(-not $SkipPythonSmoke) `
            -OpenN8nApp:$OpenN8nApp

        if (-not $startResult.Success) {
            Write-Section '启动结果'
            $startResult.Failures | ForEach-Object { Write-Fail $_ }
            exit 1
        }

        Write-Section '启动结果'
        Write-Ok 'GEO 本地栈已就绪'
        Write-Ok "Ollama: $($state.OllamaUrl)"
        Write-Ok "n8n: $($state.N8nUrl)"
        exit 0
    }
    'python-smoke' {
        Write-Section 'Python 冒烟检查'
        if (-not $state.PythonRuntime) {
            Write-Fail '未找到可用的 Python 运行时'
            exit 1
        }
        if (-not (Invoke-PythonSmoke -Runtime $state.PythonRuntime -RepoRoot $state.RepoRoot)) {
            exit 1
        }
        exit 0
    }
    'python-shell' {
        Write-Section '打开 Python Shell'
        Start-PythonShell -Runtime $state.PythonRuntime -RepoRoot $state.RepoRoot
        Write-Ok '已打开新的 PowerShell 窗口'
        exit 0
    }
    default {
        throw "不支持的 Action: $Action"
    }
}
