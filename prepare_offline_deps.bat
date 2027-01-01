@echo off
setlocal EnableExtensions
title Offline Stem Studio - Prepare Offline Wheelhouse

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"
cd /d "%APP_DIR%"

if exist "%APP_DIR%\.venv\Scripts\python.exe" (
    set "PY=%APP_DIR%\.venv\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python not found. Install Python 3.10-3.12 first.
        pause
        exit /b 1
    )
    set "PY=python"
)

if not exist "%APP_DIR%\wheels" mkdir "%APP_DIR%\wheels"

echo ================================================================
echo   Offline Stem Studio - Wheelhouse Downloader (Run While Online)
echo ================================================================
echo.
echo Choose PyTorch build to download into "%APP_DIR%\wheels":
echo   [1] CPU-only (smaller download, works on every Windows PC)
echo   [2] NVIDIA CUDA 12.4 (faster GPU acceleration, larger download)
echo.
set /p "CHOICE=Enter 1 or 2 [default=1]: "
if "%CHOICE%"=="" set "CHOICE=1"

echo.
echo [1/2] Downloading core Python wheels from requirements.txt...
if "%CHOICE%"=="2" (
    "%PY%" -m pip download --dest "%APP_DIR%\wheels" --extra-index-url https://download.pytorch.org/whl/cu124 -r "%APP_DIR%\requirements.txt"
) else (
    "%PY%" -m pip download --dest "%APP_DIR%\wheels" --extra-index-url https://download.pytorch.org/whl/cpu -r "%APP_DIR%\requirements.txt"
)
if errorlevel 1 (
    echo [ERROR] Failed downloading wheels. Check your internet connection and retry.
    pause
    exit /b 1
)

echo.
echo [2/2] Downloading PyInstaller wheel (optional, for build_exe.bat offline)...
"%PY%" -m pip download --dest "%APP_DIR%\wheels" pyinstaller

echo.
echo ================================================================
echo [SUCCESS] Offline wheelhouse ready in: "%APP_DIR%\wheels"
echo.
echo To install on an AIR-GAPPED Windows PC with Python 3.12:
echo   python -m venv .venv
echo   .venv\Scripts\pip install --no-index --find-links=./wheels -r requirements.txt
echo.
echo Also remember to copy:
echo   - "%APP_DIR%\models\"  (from download_models_once.bat)
echo   - "%APP_DIR%\bin\"     (ffmpeg.exe + ffprobe.exe)
echo ================================================================
pause
exit /b 0
