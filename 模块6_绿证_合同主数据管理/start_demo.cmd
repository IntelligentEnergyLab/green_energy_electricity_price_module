@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动模块6：绿证与绿电合同主数据管理 Demo...
if not exist node_modules (
  call npm.cmd install --ignore-scripts --no-audit --no-fund
  if errorlevel 1 exit /b 1
)
start "Module6 API" /B cmd /c "npm.cmd run backend"
timeout /t 2 /nobreak >nul
start "Module6 Web" /B cmd /c "npm.cmd run frontend"
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:5186"
