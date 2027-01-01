@echo off
setlocal
cd /d "%~dp0"

call "%~dp0install.bat"
if errorlevel 1 (
    pause
    exit /b 1
)

echo.
echo [LAUNCH] Starting Offline Stem Studio...
"%~dp0.venv\Scripts\python.exe" "%~dp0main.py"
if errorlevel 1 (
    echo [ERROR] App closed with an error.
    pause
    exit /b 1
)

endlocal