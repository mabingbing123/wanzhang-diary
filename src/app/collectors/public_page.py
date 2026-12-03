"""公开页面采集器（Playwright 浏览器自动化）。

定位：只采集「无需登录即可看到的公开页面价格」，低频、模拟人工浏览。
明确不做：破解私有接口、绕过验证码、登录墙、高频批量抓取。

使用前提：
1. 安装可选依赖： `uv add playwright` 或 `pip install playwright`
2. 下载浏览器内核： `playwright install chromium`
3. 在下方 SITE_REGISTRY 按目标站点配置选择器（默认留空 = 不启用）

未配置时，本采集器不会发起任何请求，程序照常运行。
"""

from __future__ import annotations

import asyncio
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from ..config import settings
from .base import BaseCollector, CollectedQuote, CollectorBlocked


@dataclass
class SiteConfig:
    """一个站点的采集配置。"""

    merchant: str  # 展示用的商家名
    search_url: str  # 搜索页 URL 模板，用 {kw} 占位关键词
    item_selector: str  # 商品卡片选择器
    price_selector: str  # 卡片内价格选择器
    block_markers: list[str] = field(
        default_factory=lambda: ["验证码", "滑块", "请登录", "安全验证", "访问受限"]
    )
    max_items: int = 8


# 默认空表：不配置就不采集。配置示例见 README。
SITE_REGISTRY: list[SiteConfig] = []


def _parse_price_to_cents(text: str) -> int | None:
    """从文本里提取价格并转为「分」。支持 '¥285' / '285元' / '285.00'。"""
    m = re.search(r"(\d+(?:\.\d{1,2})?)", text.replace(",", ""))
    if not m:
        return None
    yuan = float(m.group(1))
    if yuan <= 0 or yuan > 100000:  # 过滤明显异常值
        return None
    return int(round(yuan * 100))


class PublicPageCollector(BaseCollector):
    """基于 Playwright 的公开页面采集器。"""

    name = "public_page"

    def __init__(self, sites: list[SiteConfig] | None = None) -> None:
        self.sites = sites if sites is not None else SITE_REGISTRY

    async def collect(
        self, keyword: str, links: Mapping[str, str] | None = None
    ) -> list[CollectedQuote]:
        # 匿名采集器只按关键词搜公开页面，不消费链接（它连详情页都可能要登录）
        del links
        if not self.sites:
            return []

        try:
            from playwright.async_api import async_playwright
        except ImportError:  # pragma: no cover - 依赖缺失时优雅降级
            return []

        results: list[CollectedQuote] = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0 Safari/537.36"
                ),
                locale="zh-CN",
            )
            try:
                for site in self.sites:
                    prices = await self._collect_one(context, site, keyword)
                    if prices:
                        # 取该站点结果里的最低价作为该商家报价
                        results.append(CollectedQuote(merchant=site.merchant, price=min(prices)))
                    # 站点之间随机停顿，降低对服务器的打扰
                    await asyncio.sleep(
                        random.uniform(settings.crawl_min_delay, settings.crawl_max_delay)
                    )
            finally:
                await context.close()
                await browser.close()

        return results

    async def _collect_one(self, context, site: SiteConfig, keyword: str) -> list[int]:
        page = await context.new_page()
        try:
            url = site.search_url.format(kw=keyword)
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)

            body_text = await page.inner_text("body")
            if any(marker in body_text for marker in site.block_markers):
                raise CollectorBlocked(
                    f"{site.merchant} 出现验证码/登录墙，已停止采集（请改用手动录入）"
                )

            try:
                await page.wait_for_selector(site.item_selector, timeout=8000)
            except Exception:
                return []

            cards = await page.query_selector_all(site.item_selector)
            prices: list[int] = []
            for card in cards[: site.max_items]:
                try:
                    if site.price_selector:
                        el = await card.query_selector(site.price_selector)
                        text = (await el.inner_text()) if el else ""
                    else:
                        text = await card.inner_text()
                except Exception:
                    continue
                cents = _parse_price_to_cents(text)
                if cents:
                    prices.append(cents)
            return prices
        finally:
            await page.close()
