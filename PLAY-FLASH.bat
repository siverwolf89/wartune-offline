@echo off
echo ========================================
echo   Wartune Reborn - Play Flash
echo ========================================
echo.

setlocal
set ROOT=%~dp0
set PYTHON=%ROOT%python\python.exe
set UV=%ROOT%uv.exe

REM Check if server is running
netstat -an | findstr ":8080" >nul 2>&1
if errorlevel 1 (
    echo Server not running. Starting...
    start "Wartune Server" cmd /k "cd /d %ROOT%server && %UV% run --python %PYTHON% wartune-server run"
    timeout /t 3 /nobreak >nul
)

REM Check if portal is running
netstat -an | findstr ":8090" >nul 2>&1
if errorlevel 1 (
    echo Portal not running. Starting...
    start "Wartune Portal" cmd /k "cd /d %ROOT%server && %UV% run --python %PYTHON% python portal/portal.py"
    timeout /t 3 /nobreak >nul
)

REM Check Flash Player
if not exist "%ROOT%flash-player\flashplayer.exe" (
    echo [ERROR] Flash Player not found!
    pause
    exit /b 1
)

echo.
echo Launching game...
start "" "%ROOT%flash-player\flashplayer.exe" "http://127.0.0.1:8090/game/client/Loading.swf?server=1&user=tester1"
