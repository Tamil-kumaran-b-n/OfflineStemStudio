@echo off
setlocal EnableExtensions
title Offline Stem Studio - Build Portable EXE

set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"
cd /d "%APP_DIR%"

if not exist "%APP_DIR%\.venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Create and populate .venv first.
    pause
    exit /b 1
)

set "PY=%APP_DIR%\.venv\Scripts\python.exe"
set "OUT_DIR=%APP_DIR%\dist\OfflineStemStudio"

echo [1/4] Checking PyInstaller...
"%PY%" -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo PyInstaller not installed in .venv.
    if exist "%APP_DIR%\wheels" (
        echo Installing PyInstaller from local ./wheels...
        "%PY%" -m pip install --no-index --find-links="%APP_DIR%\wheels" pyinstaller
        if errorlevel 1 (
            pause
            exit /b 1
        )
    ) else (
        echo [ERROR] Install pyinstaller first: .venv\Scripts\pip install pyinstaller
        pause
        exit /b 1
    )
)

echo [2/4] Building portable Windows app (--onedir, windowed)...
set "ICON_ARGS="
if exist "%APP_DIR%\assets\app_icon.ico" (
    set "ICON_ARGS=--icon "%APP_DIR%\assets\app_icon.ico""
)

set "DATA_ARGS="
if exist "%APP_DIR%\assets" set "DATA_ARGS=%DATA_ARGS% --add-data "%APP_DIR%\assets;assets""

"%PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name "OfflineStemStudio" ^
    %ICON_ARGS% ^
    %DATA_ARGS% ^
    --collect-data demucs ^
    --collect-submodules demucs ^
    --collect-binaries sphn ^
    --collect-binaries soundfile ^
    --collect-binaries sounddevice ^
    --hidden-import=ui.modal_overlay ^
    --hidden-import=lameenc ^
    --hidden-import=safetensors ^
    --hidden-import=yaml ^
    --hidden-import=einops ^
    --hidden-import=julius ^
    "%APP_DIR%\main.py"

if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo [3/4] Preparing adjacent editable folders (models, bin)...
if not exist "%OUT_DIR%\models" mkdir "%OUT_DIR%\models"
if not exist "%OUT_DIR%\bin" mkdir "%OUT_DIR%\bin"

if exist "%APP_DIR%\models" (
    echo Copying ./models into "%OUT_DIR%\models"...
    robocopy "%APP_DIR%\models" "%OUT_DIR%\models" /E /NFL /NDL /NJH /NJS >nul
)

if exist "%APP_DIR%\bin" (
    echo Copying ./bin into "%OUT_DIR%\bin"...
    robocopy "%APP_DIR%\bin" "%OUT_DIR%\bin" /E /NFL /NDL /NJH /NJS >nul
)

echo [4/4] Done!
echo.
echo Portable 100%% offline folder created at:
echo   "%OUT_DIR%"
echo Executable:
echo   "%OUT_DIR%\OfflineStemStudio.exe"
pause
exit /b 0