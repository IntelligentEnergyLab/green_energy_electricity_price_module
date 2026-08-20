@echo off
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5186 ^| findstr LISTENING') do taskkill /PID %%a /F >nul 2>&1
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8786 ^| findstr LISTENING') do taskkill /PID %%a /F >nul 2>&1
echo 模块6演示服务已停止。
