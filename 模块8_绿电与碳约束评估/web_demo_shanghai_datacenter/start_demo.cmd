@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
start "Module8 Shanghai API" cmd /c "cd /d backend && py -3 -m uvicorn app:app --host 127.0.0.1 --port 8008"
start "Module8 Shanghai Web" cmd /c "py -3 -m http.server 5280 --bind 127.0.0.1 --directory frontend\dist"
echo Shanghai compatibility UI: http://127.0.0.1:5280
endlocal
