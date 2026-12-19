@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

if exist "%ROOT%\logs\server.pid" (
    set /p PID=<"%ROOT%\logs\server.pid"
    echo 正在停止 AI 扒谱工作室后台服务 (PID=%PID%)...
    taskkill /F /T /PID %PID% >nul 2>&1
    del /f /q "%ROOT%\logs\server.pid" >nul 2>&1
    echo 已安全停止。
) else (
    echo 未发现正在运行的后台服务。
)
timeout /t 1 /nobreak >nul
