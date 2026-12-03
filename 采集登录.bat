@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 玩账日记 · 登录采集

if not exist ".venv\Scripts\python.exe" (
  echo [X] 没找到 .venv 虚拟环境，先按 README 装好
  pause
  exit /b 1
)

echo 会弹出一个浏览器窗口，在里面把淘宝 / 京东 / 拼多多 / 闲鱼 登录好。
echo 登录一次能用几周，过期了再来一次即可。
echo.

".venv\Scripts\python.exe" scripts\browser_login.py

echo.
pause
