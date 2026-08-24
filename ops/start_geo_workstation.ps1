[CmdletBinding()]
param(
    [string]$RepoRoot = ""
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$desktopRoot = Join-Path $RepoRoot "geo_desktop"
if (-not (Test-Path -LiteralPath $desktopRoot)) {
    throw "Desktop workspace not found: $desktopRoot"
}

$msvcBin = "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64"
$sdkLib = "C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0\um\x64"
if (Test-Path -LiteralPath (Join-Path $msvcBin "link.exe")) {
    $env:Path = "$msvcBin;$env:Path"
}
if (Test-Path -LiteralPath (Join-Path $sdkLib "kernel32.lib")) {
    $env:LIB = "$sdkLib;$env:LIB"
}

$env:GEO_API_PORT = "8789"
$pnpm = (Get-Command pnpm.cmd -ErrorAction Stop).Source
Start-Process -FilePath $pnpm -ArgumentList @("tauri", "dev") -WorkingDirectory $desktopRoot -WindowStyle Hidden | Out-Null
