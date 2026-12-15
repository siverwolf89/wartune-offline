@echo off
echo ========================================
echo   Wartune Reborn - Restart Server
echo ========================================
echo.

setlocal
set ROOT=%~dp0
set PYTHON=%ROOT%python\python.exe
set UV=%ROOT%uv.exe

REM Kill existing server processes
taskkill /F /IM python.exe /FI "WINDOWTITLE eq Wartune*" 2>nul
taskkill /F /IM wartune-server.exe 2>nul
timeout /t 2 /nobreak >nul

echo Restarting server...
cd /d %ROOT%server
start "Wartune Server" cmd /k "%UV% run --python %PYTHON% wartune-server run"
echo Server restarted!
timeout /t 3 /nobreak >nul
