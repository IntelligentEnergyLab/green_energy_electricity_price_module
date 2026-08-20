@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
start "Module8 Shanghai API" cmd /c "cd /d web_demo_shanghai_datacenter\backend && py -3 -m uvicorn app:app --host 127.0.0.1 --port 8008"
start "Module8 Industrial API" cmd /c "cd /d web_demo_industrial_park\backend && py -3 -m uvicorn app:app --host 127.0.0.1 --port 8018"
start "Module8 Europe API" cmd /c "cd /d web_demo_europe_open_data\backend && py -3 -m uvicorn app:app --host 127.0.0.1 --port 8028"
start "Module8 Shanghai UI" cmd /c "py -3 -m http.server 5280 --bind 127.0.0.1 --directory web_demo_shanghai_datacenter\frontend\dist"
start "Module8 Industrial UI" cmd /c "py -3 -m http.server 5290 --bind 127.0.0.1 --directory web_demo_industrial_park\frontend\dist"
start "Module8 Europe UI" cmd /c "py -3 -m http.server 5300 --bind 127.0.0.1 --directory web_demo_europe_open_data\frontend\dist"
start "Module8 Unified Portal" /D "%~dp0web_demo_portal" cmd /k "py -3 server.py"
echo Module8 unified portal: http://127.0.0.1:5180
endlocal
