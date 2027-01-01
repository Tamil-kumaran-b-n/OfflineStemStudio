@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "REQ_FILE=%~dp0requirements.txt"
set "WHEELS_DIR=%~dp0wheels"
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

echo ============================================================
echo   Offline Stem Studio - Dependency Analyzer ^& Installer
echo ============================================================
echo.

if not exist "%REQ_FILE%" (
    echo [ERROR] requirements.txt not found!
    exit /b 1
)

echo [ANALYZE] Reading required packages from requirements.txt:
echo ------------------------------------------------------------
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
echo ------------------------------------------------------------
echo [INFO] Total packages detected: %PKG_COUNT%
echo.

REM Find Python
set "PY_CMD="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3.12 --version >nul 2>&1 && set "PY_CMD=py -3.12"
    if not defined PY_CMD set "PY_CMD=py"
)
if not defined PY_CMD (
    where python >nul 2>&1 && set "PY_CMD=python"
)
if not defined PY_CMD (
    echo [ERROR] Python 3 not found. Install Python 3.12 and check "Add to PATH".
    exit /b 1
)

REM Create .venv if missing
if not exist "%VENV_PY%" (
    echo [STEP 1/3] Creating .venv environment...
    %PY_CMD% -m venv .venv
    if errorlevel 1 exit /b 1
)

REM Ensure pip works inside .venv
"%VENV_PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo [INFO] Bootstrapping pip inside .venv...
    "%VENV_PY%" -m ensurepip --upgrade >nul 2>&1
)

REM Download into .\wheels
if not exist "%WHEELS_DIR%" mkdir "%WHEELS_DIR%"
echo [STEP 2/3] Downloading all analyzed packages into .\wheels ...
"%VENV_PY%" -m pip download -d "%WHEELS_DIR%" -r "%REQ_FILE%"
if errorlevel 1 (
    echo [ERROR] Download failed. Check internet connection.
    exit /b 1
)

REM Install from .\wheels into .venv
echo [STEP 3/3] Installing packages from .\wheels into .venv ...
"%VENV_PY%" -m pip install --no-index --find-links="%WHEELS_DIR%" -r "%REQ_FILE%"
if errorlevel 1 (
    echo [ERROR] Installation from .\wheels failed.
    exit /b 1
)

REM ============================================================
REM STEP 4/4: Auto-download Demucs models into .\models
REM ============================================================
set "MODELS_DIR=%~dp0models"
if not exist "%MODELS_DIR%" mkdir "%MODELS_DIR%"

REM Check if model weights already exist in .\models
dir /s /b "%MODELS_DIR%\*.th" "%MODELS_DIR%\*.yaml" >nul 2>&1
if errorlevel 1 (
    echo [STEP 4/4] Downloading Demucs models into .\models ...
    "%VENV_PY%" -c "import os, shutil, pathlib; from demucs.pretrained import get_model; dst = pathlib.Path(r'%MODELS_DIR%'); dst.mkdir(parents=True, exist_ok=True); [get_model(name) for name in ('htdemucs', 'htdemucs_6s')]; cache = pathlib.Path.home() / '.cache' / 'torch' / 'hub' / 'checkpoints'; print('Checking cache:', cache); [shutil.copy2(p, dst / p.name) for p in cache.glob('*') if p.is_file()]"
    if errorlevel 1 (
        echo [WARN] Automatic Demucs model download had an issue. Check internet or app settings.
    ) else (
        echo [OK] Demucs models ready in .\models
    )
) else (
    echo [OK] Local models already present in .\models
)

echo.
echo [DONE] All requirements.txt packages are downloaded and installed!
exit /b 0