@echo off
setlocal
cd /d "%~dp0"

if exist venv\Scripts\python.exe (
  set "PY=venv\Scripts\python.exe"
) else (
  set "PY=python"
)

start "Bulk Certificate Maker Server" cmd /k "%PY% app\server.py"

set "URL=http://127.0.0.1:5000"
set /a tries=0
:waitloop
powershell -Command "try { (Invoke-WebRequest -UseBasicParsing %URL%) | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel%==0 goto openbrowser
set /a tries+=1
if %tries% GEQ 20 goto openbrowser
timeout /t 1 /nobreak >nul
goto waitloop

:openbrowser
start "Bulk Certificate Maker" %URL%
endlocal
