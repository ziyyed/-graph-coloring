@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    start "Coloriage de graphes server" cmd /k "py -3 scripts\serve_demo.py"
    goto wait_for_server
)

where python >nul 2>nul
if errorlevel 1 goto missing_python
start "Coloriage de graphes server" cmd /k "python scripts\serve_demo.py"

:wait_for_server
powershell -NoProfile -ExecutionPolicy Bypass -Command "$deadline = (Get-Date).AddSeconds(90); do { try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/health' -TimeoutSec 2; Start-Process 'http://127.0.0.1:8765/'; exit 0 } catch { Start-Sleep -Milliseconds 500 } } while ((Get-Date) -lt $deadline); exit 1"
if errorlevel 1 (
    echo The interface did not start. Check the server window for Python or GCC errors.
    pause
)
exit /b

:missing_python
echo Python 3 was not found. Install Python 3 and make the py or python command available.
pause
exit /b 1
