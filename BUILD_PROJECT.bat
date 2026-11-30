@echo off
title ZeroDefect AI - Build Project
cd /d "%~dp0"

echo ===================================================
echo   ZeroDefect AI - Building Frontend Production Bundle
echo ===================================================

cd frontend
call npm run build
if errorlevel 1 (
    echo [ERROR] Frontend build failed.
    pause
    exit /b 1
)
cd ..

echo.
echo Build completed successfully (frontend\dist).
pause
