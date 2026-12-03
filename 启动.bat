@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 玩账日记

if not exist ".venv\Scripts\python.exe" (
  echo [X] 没找到 .venv 虚拟环境
  echo     先在当前目录执行：
  echo       python -m venv .venv
  echo       .venv\Scripts\python.exe -m pip install -e ".[dev]"
  pause
  exit /b 1
)

echo 正在启动玩账日记 …（关闭本窗口即停止服务）
echo 地址：http://127.0.0.1:8000

rem 等端口起来再开浏览器，避免一上来就是「无法访问」
start "" powershell -WindowStyle Hidden -Command "Start-Sleep -Seconds 5; Start-Process 'http://127.0.0.1:8000'"

".venv\Scripts\python.exe" -m app.main

echo.
echo 服务已停止。
pause
