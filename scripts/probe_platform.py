"""查价诊断：某件东西在四个平台上到底取到了什么。

「打开页面就查价」不工作时，先用它把原因定位到具体一步：

- 登录态在不在（需要先跑过 ``采集登录.bat``）；
- 页面是被登录墙 / 验证码拦了，还是选择器没命中；
- 命中的卡片文本长什么样（发给我就能对着调规则）。

用法::

    ./.venv/Scripts/python.exe scripts/probe_platform.py "塞尔达传说 王国之泪"
    ./.venv/Scripts/python.exe scripts/probe_platform.py "月姬" --headless
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.collectors.browser import (  # noqa: E402
    PROFILE_DIR,
    SITES,
    BrowserCollector,
    parse_price_cents,
    pick_price,
)


async def main() -> int:
    parser = argparse.ArgumentParser(description="四平台查价诊断")
    parser.add_argument("keyword", help="要查的关键词，如「塞尔达传说 王国之泪」")
    parser.add_argument("--headless", action="store_true", help="无头运行（看不到窗口）")
    args = parser.parse_args()

    from playwright.async_api import async_playwright

    print(f"用户目录：{PROFILE_DIR}")
    if not PROFILE_DIR.exists():
        print("！还没有登录态，先双击「采集登录.bat」登录一次")

    collector = BrowserCollector()

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=args.headless,
            locale="zh-CN",
            viewport={"width": 1440, "height": 900},
        )
        try:
            for site in SITES:
                logged = await collector._is_logged_in(context, site)  # noqa: SLF001
                print(f"\n=== {site.platform} 登录态：{'有' if logged else '无'}")
                if not logged:
                    print("    跳过了——先在「采集登录」窗口里把它登好")
                    continue
                texts = await collector._card_texts(context, site, args.keyword)  # noqa: SLF001
                if site.platform in collector.refused:
                    print("    站点拒绝自动化（返回验证 / 繁忙页）——这家登录也没用，只能手动录")
                    continue
                print(f"    取到卡片文本 {len(texts)} 条")
                for text in texts[:3]:
                    flat = " ".join(text.split())[:100]
                    print(f"      · {flat}  →  {parse_price_cents(text)}")
                print(f"    判定报价：{pick_price(texts, args.keyword)}")
        finally:
            await context.close()

    print("\n如果「取到 0 条」或「判定 None」：把上面输出发我，按真实结构调选择器。")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
