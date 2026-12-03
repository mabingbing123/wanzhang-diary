"""时间与价格时效相关工具。"""

from __future__ import annotations

from datetime import datetime

from ..config import settings

_TIMESTAMP_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d")


def days_since(timestamp: str | None) -> int:
    """计算某个时间戳距今天数（向下取整）。

    Args:
        timestamp: 数据库里的本地时间字符串，如 ``2026-12-03 17:20:00``。

    Returns:
        距今天数，最小 0；无法解析时返回 999（按「很旧」处理，宁可提示刷新）。
    """
    if not timestamp:
        return 999
    for fmt in _TIMESTAMP_FORMATS:
        try:
            parsed = datetime.strptime(timestamp, fmt)
        except (ValueError, TypeError):
            continue
        return max((datetime.now() - parsed).days, 0)
    return 999


def freshness_of(days: int) -> str:
    """把距今天数映射成时效等级。

    Args:
        days: 距今天数。

    Returns:
        ``fresh``（≤fresh_days）/ ``normal``（≤stale_days）/ ``stale``。
    """
    if days <= settings.fresh_days:
        return "fresh"
    if days <= settings.stale_days:
        return "normal"
    return "stale"
