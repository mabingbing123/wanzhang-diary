"""采集编排：调用采集器拿到报价，再落库。

采集器只负责「取数」，落库与错误聚合在这里做——
单件资产失败不会中断整轮采集，失败原因会汇总返回。
"""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from ..collectors import BaseCollector, CollectorBlocked, PublicPageCollector
from ..config import settings
from ..repositories import GameLinkRepository, GameRepository, QuoteRepository
from ..schemas import CrawlResult

logger = logging.getLogger(__name__)


class CrawlService:
    """对「关注中」的资产执行一轮采集。"""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        quotes: QuoteRepository,
        collector: BaseCollector | None = None,
        links: GameLinkRepository | None = None,
    ) -> None:
        self._session = session
        self._games = games
        self._quotes = quotes
        self._links = links
        self._collector = collector or PublicPageCollector()

    async def crawl_watchlist(self) -> CrawlResult:
        """采集所有 ``watch=1`` 的资产。

        Returns:
            ``CrawlResult``：参与数量、新增条数、被拦截站点数、错误明细。

        Raises:
            不向上抛异常：采集是后台任务，任何单点失败都只记录在 ``errors`` 里。
        """
        games = await self._games.list_watched()

        # 未配置任何采集站点时直接短路，避免无意义的浏览器启动
        sites = getattr(self._collector, "sites", None)
        if sites is not None and not sites:
            logger.info("未配置公开页面采集站点，跳过采集")
            return CrawlResult(
                games=len(games),
                collected=0,
                blocked=0,
                errors=["未配置公开页面采集站点（SITE_REGISTRY 为空）"],
            )

        # 一次拿全量链接：绑了链接的平台走商品详情页，比搜索页稳得多
        link_map: dict[int, dict[str, str]] = {}
        if self._links is not None:
            link_map = await self._links.links_by_game()
        linked = sum(len(v) for v in link_map.values())

        collected = 0
        blocked = 0
        errors: list[str] = []

        # 浏览器采集器一轮只拉一次浏览器，逐件查完再关；别每件都冷启动一个 Chromium
        limit = getattr(self._collector, "max_games", None) or settings.browser_max_games
        batch = games[:limit]
        if len(games) > len(batch):
            errors.append(f"本轮只查前 {len(batch)} 件（共 {len(games)} 件），其余等下一轮")

        try:
            for game in batch:
                try:
                    quotes = await self._collector.collect(
                        game.name, links=link_map.get(game.id, {})
                    )
                except CollectorBlocked as exc:
                    # 遇验证码 / 登录墙：立即停止该站点，绝不尝试绕过
                    blocked += 1
                    errors.append(str(exc))
                    logger.warning("采集被阻断: %s", exc)
                    continue
                except Exception as exc:  # noqa: BLE001  单件失败不影响整轮
                    errors.append(f"{game.name}: {exc}")
                    logger.exception("采集异常: %s", game.name)
                    continue

                for quote in quotes:
                    await self._quotes.add(
                        game_id=game.id,
                        merchant=quote.merchant,
                        price=quote.price,
                        source=quote.source,
                    )
                    collected += 1
        finally:
            await self._collector.aclose()

        if collected:
            await self._session.commit()

        raw_needs = getattr(self._collector, "needs_login", set()) or set()
        raw_refused = getattr(self._collector, "refused", set()) or set()
        raw_limited = getattr(self._collector, "rate_limited", set()) or set()
        # 按站点配置顺序回报（淘宝/京东/拼多多/闲鱼），别按字典序乱排
        site_order = [
            getattr(s, "platform", s) for s in getattr(self._collector, "sites", ()) or ()
        ]

        def _ordered(names: set[str]) -> list[str]:
            ordered = [p for p in site_order if p in names]
            return ordered + sorted(set(names) - set(ordered))

        needs_login = _ordered(raw_needs - raw_refused - raw_limited)
        refused = _ordered(raw_refused)
        rate_limited = _ordered(raw_limited - raw_refused)
        logger.info(
            "采集完成: games=%d collected=%d blocked=%d 待登录=%s 拒绝=%s 限流=%s",
            len(batch),
            collected,
            blocked,
            needs_login,
            refused,
            rate_limited,
        )
        from_links = int(getattr(self._collector, "from_links", 0) or 0)
        logger.info("其中 %d 条来自绑定的商品链接（本轮共 %d 条链接待查）", from_links, linked)
        return CrawlResult(
            games=len(batch),
            collected=collected,
            blocked=blocked,
            errors=errors[:20],
            needs_login=needs_login,
            refused=refused,
            rate_limited=rate_limited,
            linked=linked,
            from_links=from_links,
        )
