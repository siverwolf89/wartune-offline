@echo off
echo ========================================
echo   Wartune Reborn - Clean Package Setup
echo ========================================
echo.

setlocal
set ROOT=%~dp0
set PYTHON=%ROOT%python\python.exe
set UV=%ROOT%uv.exe

REM Check Python
if not exist "%PYTHON%" (
    echo [ERROR] Python not found in %PYTHON%
    pause
    exit /b 1
)
echo [OK] Python found: %PYTHON%

REM Check uv
if not exist "%UV%" (
    echo [ERROR] uv not found in %UV%
    pause
    exit /b 1
)
echo [OK] uv found: %UV%

REM Check CDN folder
if not exist "%ROOT%Wartune Reborn CDN (English v1.20261101)" (
    echo.
    echo [WARNING] CDN folder not found!
    echo Please download/copy the CDN assets to:
    echo   %ROOT%Wartune Reborn CDN (English v1.20261101)
    echo.
    echo Without CDN, the game will not load assets.
    echo.
    pause
)

REM Install dependencies
echo.
echo Installing server dependencies...
cd server
call "%UV%" sync --python "%PYTHON%"
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies
    pause
    exit /b 1
)
echo [OK] Dependencies installed

REM Initialize database
echo.
echo Initializing database...
call "%UV%" run --python "%PYTHON%" wartune-server db init
if errorlevel 1 (
    echo [ERROR] Failed to initialize database
    pause
    exit /b 1
)
echo [OK] Database initialized

echo.
echo ========================================
echo   Setup complete!
echo ========================================
echo.
echo To start the game:
echo   Double-click START-GAME.bat
echo.
pause
