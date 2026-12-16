@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  set PY=.venv\Scripts\python.exe
) else (
  set PY=python
)
echo Starting MEGUMI Studio...
%PY% desktop\app.py %*
if errorlevel 1 (
  echo.
  echo Startup failed. Install dependencies with:
  echo   %PY% -m pip install -r requirements-demo.txt
  echo   cd web ^&^& npm ci ^&^& npm run build
  pause
)
