@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
where python >nul 2>nul
if errorlevel 1 (
    echo Python 3 is required to run the GEO FastAPI service. 1>&2
    exit /b 1
)
python -X utf8 -m geo_mvp.cli serve-fastapi %*
