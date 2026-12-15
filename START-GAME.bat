@echo off
echo ========================================
echo   Wartune Reborn - Start Game
echo ========================================
echo.

setlocal
set ROOT=%~dp0
set PYTHON=%ROOT%python\python.exe
set UV=%ROOT%uv.exe

REM Check if server is running
netstat -an | findstr ":8080" >nul 2>&1
if errorlevel 1 (
    echo Starting server...
    start "Wartune Server" cmd /k "cd /d %ROOT%server && %UV% run --python %PYTHON% wartune-server run"
    timeout /t 3 /nobreak >nul
)

REM Check if portal is running
netstat -an | findstr ":8090" >nul 2>&1
if errorlevel 1 (
    echo Starting portal...
    start "Wartune Portal" cmd /k "cd /d %ROOT%server && %UV% run --python %PYTHON% python portal/portal.py"
    timeout /t 3 /nobreak >nul
)

REM Check if Flash Player exists
if not exist "%ROOT%flash-player\flashplayer.exe" (
    echo [ERROR] Flash Player not found!
    pause
    exit /b 1
)

REM Check CDN folder
if not exist "%ROOT%Wartune Reborn CDN (English v1.20261101)" (
    echo [WARNING] CDN folder not found!
    echo Game may not load assets properly.
    echo.
)

echo.
echo Starting game...
echo.

REM Launch Flash Player with game URL
start "" "%ROOT%flash-player\flashplayer.exe" "http://127.0.0.1:8090/game/client/Loading.swf?server=1&user=tester1"

echo Game launched!
echo.
echo Server: http://127.0.0.1:8080
echo Portal: http://127.0.0.1:8090
echo.
pause
