"""采集器（基础设施层）。

采集器只负责「拿到报价」，不写库——落库由 CrawlService 负责，保证职责单一。
所有采集器都必须遵守：只采公开可见信息、低频、遇验证码/登录墙立即停止。

两个实现：

- ``BrowserCollector``：用你自己的 Chromium 登录态查四平台价（默认，能真取到数）；
- ``PublicPageCollector``：匿名访问公开页面，四家电商基本都要登录，通常是空转，
  仅在关掉浏览器采集（``GPT_BROWSER_COLLECT=false``）时兜底。

两者都不破解站点风控签名，只读页面上已经渲染出来的价格。
"""

from ..config import settings
from .base import BaseCollector, CollectedQuote, CollectorBlocked
from .browser import SITES as BROWSER_SITES
from .browser import BrowserCollector, SiteSpec, playwright_available
from .manual import CsvParseResult, CsvQuoteRow, parse_quotes_csv
from .public_page import PublicPageCollector, SiteConfig


def build_default_collector() -> BaseCollector:
    """按配置挑采集器：能开浏览器就用浏览器，否则退回匿名采集。"""
    if settings.browser_collect and playwright_available():
        return BrowserCollector()
    return PublicPageCollector()


__all__ = [
    "BaseCollector",
    "BROWSER_SITES",
    "BrowserCollector",
    "CollectedQuote",
    "CollectorBlocked",
    "CsvParseResult",
    "CsvQuoteRow",
    "SiteConfig",
    "SiteSpec",
    "build_default_collector",
    "parse_quotes_csv",
    "playwright_available",
    "PublicPageCollector",
]
