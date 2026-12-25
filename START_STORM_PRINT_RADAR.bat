@echo off
chcp 65001 >nul
title STORM PRINT RADAR 2.4.0
cd /d "%~dp0"

set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PY_EXE=python"
if exist "%~dp0runtime\python.exe" (
    set "PY_EXE=%~dp0runtime\python.exe"
) else if exist "%USERPROFILE%\.local\bin\python.exe" (
    set "PY_EXE=%USERPROFILE%\.local\bin\python.exe"
)

"%PY_EXE%" -c "import requests, urllib3" >nul 2>&1
if errorlevel 1 (
    echo [*] Установка зависимостей Python ^(requests, urllib3^)...
    "%PY_EXE%" -m pip install requests urllib3
)

echo [*] Активация автозапуска Windows и фонового супервизора самовосстановления (Low-CPU)...
"%PY_EXE%" -B "%~dp0watchdog.py" --spawn-detached >nul 2>&1

for /L %%i in (1,1,20) do (
    "%PY_EXE%" -c "import urllib.request; op=urllib.request.build_opener(urllib.request.ProxyHandler({})); op.open('http://127.0.0.1:8765/api/health', timeout=1.5).read()" >nul 2>&1
    if not errorlevel 1 goto :server_ready
    timeout /t 1 /nobreak >nul
)

:server_ready
for /f "delims=" %%a in ('"%PY_EXE%" -c "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(('8.8.8.8',80)); print(s.getsockname()[0]); s.close()" 2^>nul') do set "LAN_IP=%%a"
echo [OK] Сервер STORM PRINT RADAR активен (защита от сбоев + автозапуск при перезагрузке Windows включены).
if defined LAN_IP echo [*] Ссылка для сотрудников в вашей локальной сети: http://%LAN_IP%:8765

set "EDGE_EXE="
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "EDGE_EXE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "EDGE_EXE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"

if defined EDGE_EXE (
    start "" "%EDGE_EXE%" --app=http://127.0.0.1:8765/?v=21 --window-size=1780,980
) else (
    start "" "http://127.0.0.1:8765/?v=21"
)
