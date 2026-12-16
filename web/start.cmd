@echo off
cd /d "%~dp0.."
if not exist .venv\Scripts\python.exe (py -m venv .venv || exit /b 1)
.venv\Scripts\python.exe -m pip install -r requirements-demo.txt -q || exit /b 1
cd web
call npm.cmd ci --no-audit --no-fund || exit /b 1
call npm.cmd run build || exit /b 1
cd ..
.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
