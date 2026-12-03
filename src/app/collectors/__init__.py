"""采集器（基础设施层）。

采集器只负责「拿到报价」，不写库——落库由 CrawlService 负责，保证职责单一。
所有采集器都必须遵守：只采公开可见信息、低频、遇验证码/登录墙立即停止。
"""

from .base import BaseCollector, CollectedQuote, CollectorBlocked
from .manual import CsvParseResult, CsvQuoteRow, parse_quotes_csv
from .public_page import PublicPageCollector, SiteConfig

__all__ = [
    "BaseCollector",
    "CollectedQuote",
    "CollectorBlocked",
    "CsvParseResult",
    "CsvQuoteRow",
    "parse_quotes_csv",
    "PublicPageCollector",
    "SiteConfig",
]
