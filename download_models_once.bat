@echo off
setlocal EnableDelayedExpansion
title Offline Stem Studio - Setup & Model Downloader

cd /d "%~dp0"
set "APP_DIR=%CD%"
set "REQ_FILE=%APP_DIR%\requirements.txt"
set "WHEELS_DIR=%APP_DIR%\wheels"
set "MODELS_DIR=%APP_DIR%\models"
set "VENV_PY=%APP_DIR%\.venv\Scripts\python.exe"

echo ================================================================
echo   Offline Stem Studio - One-Time Setup and Model Downloader
echo ================================================================
echo.

if not exist "%REQ_FILE%" (
    echo [ERROR] requirements.txt not found in "%APP_DIR%"
    pause
    exit /b 1
)

echo [ANALYZE] Reading requirements.txt:
set /a PKG_COUNT=0
for /f "usebackq tokens=* delims=" %%L in ("%REQ_FILE%") do (
    set "LINE=%%L"
    if not "!LINE!"=="" (
        if not "!LINE:~0,1!"=="#" (
            set /a PKG_COUNT+=1
            echo   !PKG_COUNT!. !LINE!
        )
    )
)
echo [INFO] Total packages: %PKG_COUNT%
echo.

set "PY_CMD="
where py >nul 2>nul
if %errorlevel%==0 (
    py -3.12 --version >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=py -3.12"
    if not defined PY_CMD set "PY_CMD=py"
)
if not defined PY_CMD (
    where python >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=python"
)
if not defined PY_CMD (
    echo [ERROR] Python 3.10-3.12 not found. Install Python 3.12 with Add to PATH.
    pause
    exit /b 1
)

if not exist "%VENV_PY%" (
    echo [1/4] Creating .venv...
    %PY_CMD% -m venv "%APP_DIR%\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv.
        pause
        exit /b 1
    )
)

"%VENV_PY%" -m pip --version >nul 2>nul
if errorlevel 1 "%VENV_PY%" -m ensurepip --upgrade >nul 2>nul

if not exist "%WHEELS_DIR%" mkdir "%WHEELS_DIR%"
echo [2/4] Downloading packages into .\wheels...
"%VENV_PY%" -m pip download -d "%WHEELS_DIR%" -r "%REQ_FILE%"
if errorlevel 1 (
    echo [ERROR] Wheel download failed.
    pause
    exit /b 1
)

echo [3/4] Installing packages from .\wheels into .venv...
"%VENV_PY%" -m pip install --no-index --find-links="%WHEELS_DIR%" -r "%REQ_FILE%"
if errorlevel 1 (
    echo [WARN] Offline install failed, trying online...
    "%VENV_PY%" -m pip install -r "%REQ_FILE%"
    if errorlevel 1 (
        echo [ERROR] Package install failed.
        pause
        exit /b 1
    )
)

if not exist "%MODELS_DIR%" mkdir "%MODELS_DIR%"
echo [4/4] Downloading Demucs models into .\models...
if exist "%APP_DIR%\scripts\download_models.py" (
    "%VENV_PY%" "%APP_DIR%\scripts\download_models.py"
) else (
    "%VENV_PY%" -c "import pathlib, shutil; from demucs.pretrained import get_model; dst=pathlib.Path(r'%MODELS_DIR%'); [get_model(m) for m in ('htdemucs','htdemucs_ft','htdemucs_6s')]; cache=pathlib.Path.home()/'.cache'/'torch'/'hub'/'checkpoints'; [shutil.copy2(p, dst/p.name) for p in cache.glob('*') if p.is_file()]"
)
if errorlevel 1 (
    echo [WARN] Model download returned an error.
    pause
    exit /b 1
)

echo.
echo [SUCCESS] Setup complete. Run run.bat to launch Offline Stem Studio.
pause
exit /b 0