@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
    py -3 start.py
) else (
    python start.py
)
if errorlevel 1 (
    echo Startup failed. Extract the full ZIP and install Python 3.11 or newer.
    pause
    exit /b 1
)
