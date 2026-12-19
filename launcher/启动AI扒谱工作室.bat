@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
title AI 扒谱工作室 · ScoreStudio

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

set "SCORE_STUDIO_ROOT=%ROOT%"
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "PYTHONPATH=%ROOT%\app"
set "PATH=%ROOT%\runtime\bin;%ROOT%\runtime\python;%ROOT%\runtime\python\Lib\site-packages\torch\lib;%PATH%"
set "HF_HOME=%ROOT%\models\hf_cache"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "HF_HUB_DISABLE_SYMLINKS_WARNING=1"
set "TORCH_HOME=%ROOT%\models\separation"
set "AUDIO_SEPARATOR_MODEL_DIR=%ROOT%\models\separation"
set "XDG_CACHE_HOME=%ROOT%\models\_xdg_cache"

if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
if not exist "%ROOT%\workspace" mkdir "%ROOT%\workspace"

echo ========================================================
echo   AI 扒谱工作室（ScoreStudio）全离线绿色版 正在启动...
echo ========================================================
echo.
echo [提示] 全部 AI 模型与采样音色已内置，全程本地离线运行。
echo [提示] 使用完毕关闭本窗口或双击「停止服务.bat」即可退出。
echo.

set "PORT=18765"
for /f %%P in ('"%ROOT%\runtime\python\python.exe" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1]); s.close()"') do set "FREEPORT=%%P"
netstat -ano | findstr ":18765 " >nul 2>&1
if %ERRORLEVEL%==0 set "PORT=%FREEPORT%"

echo [启动] 正在监听 http://127.0.0.1:%PORT% ...
start "" /b "%ROOT%\runtime\python\python.exe" -m backend.server --host 127.0.0.1 --port %PORT% > "%ROOT%\logs\server.log" 2>&1

set "READY=0"
for /l %%i in (1,1,30) do (
    "%ROOT%\runtime\python\python.exe" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:%PORT%/api/health', timeout=1)" >nul 2>&1
    if !ERRORLEVEL!==0 (
        set "READY=1"
        goto :open_browser
    )
    timeout /t 1 /nobreak >nul
)

:open_browser
if "%READY%"=="1" (
    echo [就绪] 正在自动打开浏览器工作台：http://127.0.0.1:%PORT%
    start "" "http://127.0.0.1:%PORT%"
    echo.
    echo 如浏览器未自动弹出，请手动访问：http://127.0.0.1:%PORT%
    echo 按任意键将停止后台服务并退出...
    pause >nul
    call "%ROOT%\停止服务.bat"
) else (
    echo [错误] 服务启动超时，请查看日志：%ROOT%\logs\server.log
    pause
)
