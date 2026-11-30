@echo off
title ZeroDefect AI - Install Dependencies
cd /d "%~dp0"

echo ===================================================
echo   ZeroDefect AI - Installing Dependencies
echo ===================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    python -m venv .venv
)

echo [2/3] Installing Python packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" -m pip install pytest httpx

echo [3/3] Installing Frontend npm dependencies...
cd frontend
call npm install
cd ..

echo.
echo Dependencies installed successfully!
echo Next: Run BUILD_PROJECT.bat or double-click START_PROJECT.bat.
pause
