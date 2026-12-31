@echo off
setlocal EnableExtensions
title Offline Stem Studio

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"
cd /d "%APP_DIR%"

REM --- Strict 100% offline environment variables ---
set "TORCH_HOME=%APP_DIR%\models"
set "DEMUCS_CACHE=%APP_DIR%\models"
set "HF_HOME=%APP_DIR%\models\hf"
set "HF_HUB_CACHE=%APP_DIR%\models\hub"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "DO_NOT_TRACK=1"
set "PYTHONUNBUFFERED=1"

REM --- Prepend bundled ./bin for local ffmpeg.exe and ffprobe.exe ---
if exist "%APP_DIR%\bin" (
    set "PATH=%APP_DIR%\bin;%PATH%"
)

REM --- Activate local .venv and launch app (forwarding any drag-dropped file args) ---
if exist "%APP_DIR%\.venv\Scripts\pythonw.exe" (
    start "" "%APP_DIR%\.venv\Scripts\pythonw.exe" "%APP_DIR%\main.py" %*
    exit /b 0
)

if exist "%APP_DIR%\.venv\Scripts\python.exe" (
    "%APP_DIR%\.venv\Scripts\python.exe" "%APP_DIR%\main.py" %*
    exit /b %ERRORLEVEL%
)

echo [ERROR] Local virtual environment (.venv) not found in:
echo   "%APP_DIR%\.venv"
echo.
echo Run setup on this PC first:
echo   python -m venv .venv
echo   .venv\Scripts\pip install --no-index --find-links=./wheels -r requirements.txt
pause
exit /b 1
