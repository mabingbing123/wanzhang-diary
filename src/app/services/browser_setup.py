"""拉起「登录采集」窗口（本机 GUI 操作，不走网络）。

看板右上角按钮和后端都指向这里：起一个独立的 Chromium 窗口，
用户在里面扫码登录四家平台，登录态写进 ``data/browser-profile``。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..collectors.browser import PROFILE_DIR, playwright_available
from ..config import PROJECT_ROOT

SCRIPT = Path(PROJECT_ROOT) / "scripts" / "browser_login.py"


def launch_login_window() -> tuple[bool, str]:
    """启动登录脚本。

    Returns:
        ``(是否已启动, 给用户看的一句话)``。脚本是独立进程，接口不等它结束。
    """
    if not playwright_available():
        return False, "没装 playwright 依赖，先执行 pip install playwright 再试"
    if not SCRIPT.exists():
        return False, f"找不到登录脚本：{SCRIPT}"

    kwargs: dict = {"cwd": str(PROJECT_ROOT)}
    if sys.platform == "win32":
        # 单独开一个控制台窗口：脚本里要等你按回车
        kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE

    try:
        subprocess.Popen([sys.executable, str(SCRIPT)], **kwargs)  # noqa: S603
    except OSError as exc:
        return False, f"登录窗口没起来：{exc}"

    return True, f"已弹出登录窗口：扫码登录后回窗口按回车，登录态存在 {PROFILE_DIR.name}/ 下"
