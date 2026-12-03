"""打开采集用的浏览器窗口，让你手动登录一次四家平台。

用法（推荐直接双击项目根目录的 ``采集登录.bat``）::

    ./.venv/Scripts/python.exe scripts/browser_login.py

做的事：

1. 用 ``data/browser-profile`` 这份用户目录拉起一个 **可见的** Chromium；
2. 依次打开淘宝 / 京东 / 拼多多 / 闲鱼的登录页，你在窗口里扫码登录；
3. 回到命令行按回车，脚本检查各站登录 cookie 是否到位，打印结果并关窗口。

之后看板「打开即查」就会沿用这份登录态。登录态过期（一般几周）再来一次即可。
"""

from __future__ import annotations

import asyncio
import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.collectors.browser import PROFILE_DIR, SITES  # noqa: E402

LOGIN_URLS: dict[str, str] = {
    "淘宝": "https://login.taobao.com/",
    "京东": "https://passport.jd.com/new/login.aspx",
    "拼多多": "https://mobile.yangkeduo.com/login.html",
    "闲鱼": "https://www.goofish.com/",
}


async def _check(context) -> dict[str, bool]:
    """逐站检查关键登录 cookie 是否还在。"""
    status: dict[str, bool] = {}
    for site in SITES:
        ok = False
        for domain, name in site.login_cookies:
            try:
                cookies = await context.cookies(f"https://{domain.lstrip('.')}/")
            except Exception:  # noqa: BLE001
                continue
            if any(c.get("name") == name and c.get("value") for c in cookies):
                ok = True
                break
        status[site.platform] = ok
    return status


async def main() -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("没装 playwright。先执行： ./.venv/Scripts/python.exe -m pip install playwright")
        print("再执行： ./.venv/Scripts/python.exe -m playwright install chromium")
        return 1

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"浏览器用户目录：{PROFILE_DIR}")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            locale="zh-CN",
            viewport={"width": 1440, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        for platform, url in LOGIN_URLS.items():
            page = await context.new_page()
            with contextlib.suppress(Exception):  # 打不开就让用户自己在窗口里点
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            print(f"  已打开 {platform}：{url}")

        print()
        print("=" * 62)
        print("在弹出的浏览器窗口里把四个平台都登录好（扫码就行），")
        print("登录完成后回到这个命令行窗口，按回车继续。")
        print("只登其中一两个也可以，其余平台会老实显示「未登录」。")
        print("=" * 62)
        await asyncio.to_thread(input, "登录完成后按回车 > ")

        status = await _check(context)
        print()
        print("登录态检查：")
        for platform, ok in status.items():
            print(f"  {platform:<4} {'已登录 ✓' if ok else '未登录 ✗'}")
        ready = [p for p, ok in status.items() if ok]
        print()
        if ready:
            print(f"可以直接用了：{' / '.join(ready)} 会自动查价。")
        else:
            print("一个都没登上，看板会提示「未登录」，价格仍用手动录入的那份。")

        await context.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
