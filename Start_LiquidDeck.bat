@echo off
chcp 65001 >nul
title LiquidDeck
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [Loi] May tinh chua cai Python 3.
    echo Tai tai https://www.python.org/downloads/ va nho tich o "Add Python to PATH".
    pause
    exit /b 1
)
python server.py
pause
