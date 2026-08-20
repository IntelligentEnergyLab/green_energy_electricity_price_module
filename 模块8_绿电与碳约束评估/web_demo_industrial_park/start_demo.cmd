@echo off
cd /d "%~dp0"
if not exist "frontend\node_modules" call npm.cmd --prefix frontend install
start "Module8 Industrial API" /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8018"
start "Module8 Industrial Web" /D "%~dp0frontend" cmd /k "npm.cmd run dev -- --host 127.0.0.1 --port 5290"
