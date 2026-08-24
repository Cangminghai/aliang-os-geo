@echo off
setlocal

:: Launch the native AliangOS-GEO desktop app without leaving a console window open.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0ops\start_geo_workstation.ps1" -RepoRoot "%~dp0."
exit /b 0
