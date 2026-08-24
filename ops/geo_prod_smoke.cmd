@echo off
setlocal
where pwsh >nul 2>nul
if errorlevel 1 (
    echo PowerShell 7 or newer is required to run geo_prod_smoke.ps1. 1>&2
    exit /b 1
)
pwsh -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0geo_prod_smoke.ps1" %*
exit /b %ERRORLEVEL%
