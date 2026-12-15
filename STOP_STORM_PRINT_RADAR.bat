@echo off
chcp 65001 >nul
title STORM PRINT RADAR 2.0.1 - Остановка
cd /d "%~dp0"

set "PYTHONUTF8=1"
set "PY_EXE=python"
if exist "%~dp0runtime\python.exe" (
    set "PY_EXE=%~dp0runtime\python.exe"
) else if exist "%USERPROFILE%\.local\bin\python.exe" (
    set "PY_EXE=%USERPROFILE%\.local\bin\python.exe"
)

echo [*] Отключение автозапуска и штатная остановка фонового сервера STORM PRINT RADAR...
"%PY_EXE%" -B "%~dp0watchdog.py" --stop --disable-autostart
echo [OK] Сервер и супервизор остановлены. Для повторного включения запустите START_STORM_PRINT_RADAR.bat
pause
