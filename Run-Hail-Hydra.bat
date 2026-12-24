@echo off
setlocal
cd /d "%~dp0"
title Hail Hydra

if exist "accounts.txt" goto :run

if exist "accounts.example.txt" copy /Y "accounts.example.txt" "accounts.txt" >nul
echo accounts.txt was created.
echo Edit accounts.txt: add your game accounts as  id,password  one per line,
echo save the file, then close Notepad to start Hail Hydra.
echo.
if exist "accounts.txt" notepad "accounts.txt"

:run
if not exist "accounts.txt" (
    echo [ERROR] accounts.txt is missing.
    pause
    exit /b 1
)

if exist "hail-hydra-gui.exe" (
    start "" "hail-hydra-gui.exe"
    exit /b 0
)

if exist "gui.py" (
    where pythonw >nul 2>nul
    if not errorlevel 1 (
        start "" pythonw "gui.py"
        exit /b 0
    )
    where python >nul 2>nul
    if not errorlevel 1 (
        start "" python "gui.py"
        exit /b 0
    )
)

if exist "hail-hydra.exe" (
    echo Starting Hail Hydra... (close this window or press Ctrl+C to stop)
    echo.
    "hail-hydra.exe" run --task quest %*
    echo.
    echo Hail Hydra stopped. Press any key to close this window...
    pause >nul
    exit /b 0
)

echo [ERROR] hail-hydra-gui.exe, hail-hydra.exe or gui.py not found beside this launcher.
echo Extract the whole hail-hydra folder first.
echo.
pause
exit /b 1
