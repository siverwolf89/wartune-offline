@echo off
echo ========================================
echo   Wartune Reborn - Fix Loading
echo ========================================
echo.

setlocal
set ROOT=%~dp0

echo Stopping Ruffle/Flash Player...
taskkill /F /IM ruffle.exe 2>nul
taskkill /F /IM flashplayer.exe 2>nul
timeout /t 2 /nobreak >nul

echo Clearing Ruffle cache...
set RUFFLE_CACHE=%LOCALAPPDATA%\ruffle
if exist "%RUFFLE_CACHE%" (
    rmdir /S /Q "%RUFFLE_CACHE%\SharedObjects" 2>nul
    echo [OK] Cleared SharedObjects
) else (
    echo [INFO] No Ruffle cache found
)

echo.
echo Done! You can now restart the game.
pause
