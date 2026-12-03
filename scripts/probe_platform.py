"""查价诊断：某件东西在四个平台上到底取到了什么。

「打开页面就查价」不工作时，先用它把原因定位到具体一步：

- 登录态在不在（需要先跑过 ``采集登录.bat``）；
- 页面是被登录墙 / 验证码拦了，还是选择器没命中；
- 命中的卡片文本长什么样（发给我就能对着调规则）；
- 加 ``--net`` 还能看到页面自己发出的接口返回了什么（区分「服务端不给数据」
  和「我们的选择器没抓到」）。

**第一个参数给网址时进入「详情页诊断」**——这是绑了商品链接之后最该验的一条路。

用法::

    ./.venv/Scripts/python.exe scripts/probe_platform.py "塞尔达传说 王国之泪"
    ./.venv/Scripts/python.exe scripts/probe_platform.py "月姬" --headless
    ./.venv/Scripts/python.exe scripts/probe_platform.py "月姬" --net
    ./.venv/Scripts/python.exe scripts/probe_platform.py https://item.jd.com/100012043978.html
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.collectors.browser import (  # noqa: E402
    PROFILE_DIR,
    SITES,
    BrowserCollector,
    has_price_marker,
    parse_price_cents,
    pick_price,
)
from app.collectors.links import detect_platform  # noqa: E402

_PRICE_KEY = re.compile(
    r'"[A-Za-z_]{0,24}[Pp]rice[A-Za-z_]{0,16}"\s*:\s*("[^"]{0,20}"|\d+(?:\.\d+)?)'
)


def _price_hit(body: str) -> str | None:
    """在接口返回里找第一个价格字段，找到就附带一点上下文。"""
    m = _PRICE_KEY.search(body)
    if not m:
        return None
    return f"{m.group(0)[:60]}   …{body[max(0, m.start() - 40) : m.start()][-40:]}"


async def _net_probe(context, site, keyword: str) -> tuple[int, list[str]]:
    """只听不看：记录页面自己发出的 JSON 响应，不伪造任何请求。

    这是把「服务端到底给没给数据」和「我们选择器有没有写错」分开的关键一步：
    接口里明明有价格、DOM 却抓不到 → 改选择器；接口本身就是空 / 被拒 → 改不了，
    除非去破签名，那事不做。
    """
    stats = {"json": 0}
    hits: list[str] = []

    async def _record(resp) -> None:
        try:
            ctype = (resp.headers.get("content-type") or "").lower()
            if "json" not in ctype:
                return
            stats["json"] += 1
            body = await resp.text()
        except Exception:  # noqa: BLE001  页面关掉时读 body 会失败，忽略
            return
        hit = _price_hit(body)
        if hit:
            hits.append(f"    {resp.status} {len(body):>7}B {resp.url[:80]}\n        {hit}")

    page = await context.new_page()

    def _on_response(resp) -> None:
        asyncio.create_task(_record(resp))

    page.on("response", _on_response)
    try:
        url = site.search_url.format(kw=urllib.parse.quote(keyword))
        await page.goto(url, wait_until="domcontentloaded", timeout=25000)
        await page.wait_for_timeout(6000)  # 给首屏的异步请求留出回来时间
    except Exception as exc:  # noqa: BLE001
        hits.append(f"    打开失败：{exc}")
    finally:
        await page.close()
    return stats["json"], hits


async def _probe_detail(context, site, url: str) -> int | None:
    """打开一条商品详情页，把「能不能读出价、卡在哪一步」逐层打出来。"""
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2200)

        print(f"    最终 URL：{page.url}")
        if page.url != url:
            print("    ！被跳转了——多半是风控页 / 登录页 / 商品已下架")
        body = " ".join((await page.inner_text("body")).split())
        print(f"    页面开头：{body[:150]}")

        hits = 0
        for selector in site.detail_price_selectors:
            try:
                nodes = await page.query_selector_all(selector)
            except Exception as exc:  # noqa: BLE001
                print(f"    {selector} → 选择器报错 {exc}")
                continue
            if not nodes:
                continue
            hits += 1
            text = ""
            try:
                text = (await nodes[0].inner_text()).strip()
            except Exception:  # noqa: BLE001
                text = ""
            if not text:
                text = (await nodes[0].get_attribute("content")) or ""
            print(
                f"    {selector} → {len(nodes)} 个，首个：{text[:50]!r} = {parse_price_cents(text)}"
            )

        if not hits:
            raw = await page.evaluate("() => document.body.innerText.slice(0, 4000)")
            print(f"    价格选择器全落空；正文含价格记号：{has_price_marker(raw or '')}")
    finally:
        await page.close()
    return None


async def main() -> int:
    parser = argparse.ArgumentParser(description="四平台查价诊断")
    parser.add_argument(
        "keyword",
        help="要查的关键词，如「塞尔达传说 王国之泪」；给它一条商品网址则进入详情页诊断",
    )
    parser.add_argument("--headless", action="store_true", help="无头运行（看不到窗口）")
    parser.add_argument("--net", action="store_true", help="额外记录页面自己发出的接口响应")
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
            platform = detect_platform(args.keyword)
            if platform and args.keyword.startswith("http"):
                site = next(s for s in SITES if s.platform == platform)
                print(f"\n=== {platform} 详情页诊断")
                await _probe_detail(context, site, args.keyword)
                price = await collector._item_price(  # noqa: SLF001
                    context, site, args.keyword, ""
                )
                print(f"\n  采集器判定价格：{price}")
                if site.platform in collector.rate_limited:
                    print("  归类：被限流（等几分钟再试）")
                elif site.platform in collector.refused:
                    print("  归类：拒绝自动化（只能手动录）")
                elif site.platform in collector.needs_login:
                    print("  归类：详情页要求登录")
                elif price is None:
                    print("  归类：页面打开了但没读到价格——选择器要按上面的结构调")
                return 0

            for site in SITES:
                logged = await collector._is_logged_in(context, site)  # noqa: SLF001
                print(f"\n=== {site.platform} 登录态：{'有' if logged else '无'}")
                if not logged:
                    print("    跳过了——先在「采集登录」窗口里把它登好")
                    continue
                texts = await collector._card_texts(context, site, args.keyword)  # noqa: SLF001
                blocked_why = ""
                if site.platform in collector.refused:
                    blocked_why = "站点拒绝自动化（返回风控页）——登录也没用，只能手动录"
                elif site.platform in collector.rate_limited:
                    blocked_why = "只是被限流（访问频繁），过几分钟再跑一次就好"
                elif site.platform in collector.needs_login:
                    blocked_why = "页面显示未登录——这个站的 cookie 在，但会话已失效，需要重扫"
                if blocked_why:
                    print(f"    {blocked_why}")
                    # 被挡时更要知道是不是「接口自己就没数据」
                    if args.net:
                        count, hits = await _net_probe(context, site, args.keyword)
                        print(
                            f"    页面自己发了 {count} 条 JSON 响应，其中 {len(hits)} 条带价格字段"
                        )
                        for line in hits[:5]:
                            print(line)
                    continue
                print(f"    取到卡片文本 {len(texts)} 条")
                for text in texts[:3]:
                    flat = " ".join(text.split())[:100]
                    print(f"      · {flat}  →  {parse_price_cents(text)}")
                print(f"    判定报价：{pick_price(texts, args.keyword)}")
                if args.net:
                    count, hits = await _net_probe(context, site, args.keyword)
                    print(f"    页面自己发了 {count} 条 JSON 响应，其中 {len(hits)} 条带价格字段")
                    for line in hits[:5]:
                        print(line)
        finally:
            await context.close()

    print("\n如果「取到 0 条」或「判定 None」：把上面输出发我，按真实结构调选择器。")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
