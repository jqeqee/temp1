@echo off
REM Auto-restarting launcher for the Upbit listing bot on Windows.
REM Designed for both manual foreground runs (Ctrl+C exits) and Task Scheduler.

setlocal
set SCRIPT_DIR=%~dp0
set REPO_ROOT=%SCRIPT_DIR%..
set VENV_PY=%REPO_ROOT%\.venv\Scripts\python.exe

if not exist "%VENV_PY%" (
    echo [error] venv not found at %VENV_PY%
    echo Run setup.ps1 first.
    exit /b 1
)

REM Create logs directory
if not exist "%SCRIPT_DIR%logs" mkdir "%SCRIPT_DIR%logs"

:loop
echo [%date% %time%] starting upbit_listing_arbitrage.main
pushd "%REPO_ROOT%"
"%VENV_PY%" -m upbit_listing_arbitrage.main >> "%SCRIPT_DIR%logs\bot.log" 2>&1
set EC=%errorlevel%
popd

echo [%date% %time%] bot exited with code %EC%; restart in 5s >> "%SCRIPT_DIR%logs\bot.log"
echo [%date% %time%] bot exited with code %EC%; restart in 5s

REM Allow Ctrl+C to actually exit the loop in foreground mode
timeout /t 5 /nobreak >nul
if errorlevel 1 goto end

goto loop

:end
endlocal
