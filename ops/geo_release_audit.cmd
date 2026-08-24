@echo off
setlocal
where pwsh >nul 2>nul
if errorlevel 1 (
    echo PowerShell 7 or newer is required to run geo_release_audit.ps1. 1>&2
    exit /b 1
)
pwsh -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0geo_release_audit.ps1" %*
exit /b %ERRORLEVEL%
