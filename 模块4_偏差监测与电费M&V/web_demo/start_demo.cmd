@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -m venv .venv
call ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
start "Module4 API" cmd /k "pushd ""%~dp0backend"" && ""%~dp0.venv\Scripts\python.exe"" -m uvicorn app.main:app --reload --port 8000"
start "Module4 Frontend" cmd /k "npm.cmd install --prefix ""%~dp0frontend"" && node ""%~dp0frontend\node_modules\vite\bin\vite.js"" --root ""%~dp0frontend"""
echo Backend API: http://127.0.0.1:8000/docs
echo Frontend: wait for Vite to print its Local URL (normally http://127.0.0.1:5173)
endlocal
