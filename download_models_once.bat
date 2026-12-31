@echo off
setlocal EnableExtensions
title Offline Stem Studio - Install Dependencies & Download Models

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"
cd /d "%APP_DIR%"

echo ================================================================
echo   Offline Stem Studio - One-Time Setup & Model Downloader
echo ================================================================
echo.

REM --- Step 1: Ensure Python virtual environment (.venv) exists ---
if exist "%APP_DIR%\.venv\Scripts\python.exe" (
    set "PY=%APP_DIR%\.venv\Scripts\python.exe"
    echo [1/3] Found existing virtual environment: "%APP_DIR%\.venv"
) else (
    echo [1/3] Creating local virtual environment (.venv)...
    set "SYS_PY="
    where py >nul 2>nul && (
        py -3.12 --version >nul 2>nul && set "SYS_PY=py -3.12"
    )
    if not defined SYS_PY (
        where python >nul 2>nul && set "SYS_PY=python"
    )
    if not defined SYS_PY (
        echo [ERROR] Python 3.10-3.12 was not found.
        echo         Please install Python 3.12 (64-bit) with "Add Python to PATH" checked.
        pause
        exit /b 1
    )
    %SYS_PY% -m venv "%APP_DIR%\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv.
        pause
        exit /b 1
    )
    set "PY=%APP_DIR%\.venv\Scripts\python.exe"
    echo       Created "%APP_DIR%\.venv"
)

REM --- Step 2: Install / verify Python dependencies from requirements.txt ---
echo.
echo [2/3] Checking and installing Python dependencies...
if exist "%APP_DIR%\wheels" (
    echo       Found local ./wheels folder — installing offline...
    "%PY%" -m pip install --no-index --find-links="%APP_DIR%\wheels" -r "%APP_DIR%\requirements.txt"
    if errorlevel 1 (
        echo [WARNING] Offline wheel install had errors. Retrying online...
        "%PY%" -m pip install -r "%APP_DIR%\requirements.txt"
    )
) else (
    "%PY%" -c "import PySide6, torch, demucs, scipy, soundfile, sounddevice, lameenc, sphn, huggingface_hub, yaml" >nul 2>nul
    if errorlevel 1 (
        call :install_online
        if errorlevel 1 exit /b 1
    ) else (
        echo       All required Python packages are already installed.
    )
)

REM --- Step 3: Download Demucs models into ./models ---
echo.
echo [3/3] Downloading Demucs models (htdemucs, htdemucs_ft, htdemucs_6s) into:
echo       "%APP_DIR%\models"
echo       (If models already exist locally or in HF cache, they are copied/skipped.)
echo.

"%PY%" "%APP_DIR%\scripts\download_models.py" %*
set "RC=%ERRORLEVEL%"

echo.
echo ================================================================
if "%RC%"=="0" (
    echo [SUCCESS] Setup complete! Models are ready in "%APP_DIR%\models".
    echo           Double-click "run.bat" to launch Offline Stem Studio!
) else (
    echo [WARNING] Setup finished with model download errors (code %RC%).
)
echo ================================================================
pause
exit /b %RC%

:install_online
echo       Installing required packages from requirements.txt...
"%PY%" -m pip install --upgrade pip
echo.
echo       Choose PyTorch build to install:
echo         [1] CPU-only (works on every Windows PC, smaller download)
echo         [2] NVIDIA CUDA 12.4 (faster GPU acceleration, larger download)
set "PT_CHOICE=1"
set /p "PT_CHOICE=      Enter 1 or 2 [default=1]: "
if "%PT_CHOICE%"=="2" (
    "%PY%" -m pip install --extra-index-url https://download.pytorch.org/whl/cu124 -r "%APP_DIR%\requirements.txt"
) else (
    "%PY%" -m pip install --extra-index-url https://download.pytorch.org/whl/cpu -r "%APP_DIR%\requirements.txt"
)
if errorlevel 1 (
    echo [ERROR] Package installation failed. Check your internet connection and retry.
    pause
    exit /b 1
)
exit /b 0
