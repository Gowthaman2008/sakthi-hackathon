@echo off
title ZeroDefect AI - Unified Server (http://localhost:3000)
cd /d "%~dp0"

echo ===================================================
echo   ZeroDefect AI - Predict. Prevent. Protect.
echo   Unified Server on http://localhost:3000
echo ===================================================

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment .venv not found.
    echo Please run INSTALL_DEPENDENCIES.bat first.
    pause
    exit /b 1
)

start "" cmd /c "timeout /t 4 /nobreak >nul && start http://localhost:3000"
call npm start
pause
