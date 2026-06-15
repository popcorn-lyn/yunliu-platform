@echo off
cd /d "%~dp0"

set PORT=8010
set URL=http://127.0.0.1:%PORT%

if not exist ".venv\Scripts\python.exe" (
  echo Project environment was not found: .venv
  echo Please run this command in the project folder first:
  echo python -m venv .venv
  pause
  exit /b 1
)

echo Checking service on %URL% ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri '%URL%/api/status' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"

if errorlevel 1 (
  echo Starting Zhifutong service on %URL% ...
  echo Keep this window open while using the system.
  start "" powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Sleep -Seconds 3; Start-Process '%URL%'"
  ".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port %PORT%
  echo.
  echo Service stopped or failed to start. Please send the message above to Codex.
  pause
  exit /b 1
) else (
  echo Service is already running.
  start "" "%URL%"
  pause
  exit /b 0
)
