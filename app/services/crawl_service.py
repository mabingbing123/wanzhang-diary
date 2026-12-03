"""采集编排：把采集器结果写入数据库，并记录日志。"""

from __future__ import annotations

import asyncio
import logging

from ..repositories import add_quote, list_games
from .collectors.base import CollectorBlocked
from .collectors.public_page import PublicPageCollector

logger = logging.getLogger("gpt.crawl")


def crawl_watchlist() -> dict:
    """对「关注」状态的资产执行一轮采集（同步入口，供定时任务调用）。

    Returns:
        {"games": int, "collected": int, "blocked": int, "errors": [str]}
    """
    games = [g for g in list_games() if g["watch"] == 1]
    collector = PublicPageCollector()

    # 未配置任何采集站点时直接返回，避免无意义的 asyncio 调用
    if not collector.sites:
        logger.info("未配置公开页面采集站点，跳过采集")
        return {"games": len(games), "collected": 0, "blocked": 0,
                "errors": ["未配置公开页面采集站点（SITE_REGISTRY 为空）"]}

    collected = 0
    blocked = 0
    errors: list[str] = []

    for g in games:
        try:
            quotes = asyncio.run(collector.collect(g["name"]))
        except CollectorBlocked as e:
            blocked += 1
            errors.append(str(e))
            logger.warning("采集被阻断: %s", e)
            continue
        except Exception as e:  # 单个游戏失败不影响整轮
            errors.append(f"{g['name']}: {e}")
            logger.exception("采集异常")
            continue

        for q in quotes:
            add_quote(game_id=g["id"], merchant=q.merchant,
                      price=q.price, source=q.source)
            collected += 1

    logger.info("采集完成: games=%d collected=%d blocked=%d",
                len(games), collected, blocked)
    return {
        "games": len(games),
        "collected": collected,
        "blocked": blocked,
        "errors": errors[:20],
    }
