@echo off
chcp 65001 >nul
setlocal
title STORM PRINT RADAR - Public HTTPS Tunnel

echo ====================================================================
echo   STORM PRINT RADAR - Публичный HTTPS-доступ без выделенного IP
echo ====================================================================
echo.

where cloudflared >nul 2>&1
if errorlevel 1 (
    echo [!] Утилита cloudflared не найдена в PATH.
    echo Установите ее одной командой:
    echo     winget install --id Cloudflare.cloudflared
    echo После установки запустите этот скрипт снова.
    echo.
    pause
    exit /b 1
)

echo [1/2] Проверка локального сервера на http://127.0.0.1:8765 ...
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8765/api/health' -TimeoutSec 3; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if errorlevel 1 (
    echo [+] Локальный сервер не запущен - запускаем START_STORM_PRINT_RADAR.bat ...
    call "%~dp0START_STORM_PRINT_RADAR.bat"
    timeout /t 4 /nobreak >nul
)

echo [2/2] Открываем HTTPS-туннель Cloudflare к http://127.0.0.1:8765 ...
echo.
echo   После появления ссылки вида https://xxxx.trycloudflare.com:
echo   1) Откройте ее напрямую в браузере с любого устройства;
echo   2) Или подключите к GitHub Pages:
echo      https://lantaservice.github.io/STORM_PRINT_RADAR/?api=https://xxxx.trycloudflare.com
echo.
echo   Для остановки туннеля нажмите Ctrl+C.
echo ====================================================================
cloudflared tunnel --url http://127.0.0.1:8765
endlocal
