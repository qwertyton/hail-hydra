@echo off
setlocal
cd /d "%~dp0"
title Hail Hydra

if not exist "hail-hydra.exe" (
    echo [ERROR] hail-hydra.exe not found beside this launcher.
    echo Extract the whole hail-hydra folder first.
    echo.
    pause
    exit /b 1
)

if not exist "accounts.txt" (
    if exist "accounts.example.txt" copy /Y "accounts.example.txt" "accounts.txt" >nul
    echo accounts.txt was created.
    echo Edit accounts.txt: add your game accounts as  id,password  one per line,
    echo save the file, then close Notepad to start the bot.
    echo.
    if exist "accounts.txt" notepad "accounts.txt"
)

if not exist "accounts.txt" (
    echo [ERROR] accounts.txt is missing.
    pause
    exit /b 1
)

echo Starting Hail Hydra... (close this window or press Ctrl+C to stop)
echo.
"hail-hydra.exe" run --task quest %*
echo.
echo Hail Hydra stopped. Press any key to close this window...
pause >nul
