"""「打开页面就查一轮行情」的执行器。

用户每次打开看板，前端都会打一次 ``POST /api/v1/board/refresh``；
这里负责决定「这一轮到底要不要真的去查」：

- 已经在查 → 直接回 ``busy``，不叠加请求；
- 距离上一轮不到冷却时间 → 回 ``cooling`` 并告诉还差几秒（F5 连点不会把站点打疼）；
- 否则跑一轮采集，把结果落库并回报条数。

采集源是可插拔的（见 ``collectors/``）。默认的 ``BrowserCollector`` 直接复用
``data/browser-profile`` 里你自己的登录态去查四平台价格，不破解任何风控签名；
如果这套登录态还没建立，这一轮会回报 ``needs_login``，让界面明确提示
「去登录采集扫一次码」，而不是假装查过了。
"""

from __future__ import annotations

import logging
import time
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..collectors import BaseCollector, build_default_collector
from ..config import settings
from ..repositories import GameLinkRepository, GameRepository, QuoteRepository
from ..schemas import RefreshReport
from .crawl_service import CrawlService

logger = logging.getLogger(__name__)

# 进程内共享状态：单进程部署，模块级变量就够，不必上数据库。
# 用布尔标记而不是 asyncio.Lock：检查与置位之间没有 await，单线程下天然原子；
# 而模块级 Lock 会绑定到第一个事件循环，测试里换循环就炸。
_RUNNING = False
_LAST_RUN: float | None = None  # time.monotonic()，只用来算冷却
_LAST_CHECK_AT: datetime | None = None
# 上一轮有哪些平台没登录：冷却期里也要能把这句话带出来，不然用户永远看不到提示
_LAST_NEEDS: list[str] = []
_LAST_REFUSED: list[str] = []
_LAST_LIMITED: list[str] = []


def last_check_text() -> str:
    """最近一次查价时间（HH:MM:SS）；今天没查过返回空串。"""
    if _LAST_CHECK_AT is None or _LAST_CHECK_AT.date() != datetime.now().date():
        return ""
    return _LAST_CHECK_AT.strftime("%H:%M:%S")


def _describe(report: RefreshReport) -> str:
    """把报告翻成一句人话，直接显示在页面顶部。"""
    if report.skipped == "busy":
        return "上一轮行情查询还在跑，这次先不重复发起"
    if report.skipped == "cooling":
        hints: list[str] = []
        if _LAST_NEEDS:
            hints.append(f"{_LAST_NEEDS[0]} 等还没登录，点「登录采集」补一次")
        if _LAST_LIMITED:
            hints.append(f"{_LAST_LIMITED[0]} 刚才被限流了，过几分钟再查")
        if _LAST_REFUSED:
            hints.append(f"{_LAST_REFUSED[0]} 拒绝自动化，只能手动录一次")
        tail = ("；" + "；".join(hints)) if hints else ""
        return f"刚查过，{report.wait_seconds} 秒后可以再查{tail}"
    if report.skipped == "disabled":
        return "自动查价已在配置里关闭（GPT_REFRESH_ON_OPEN=false）"
    if not report.has_sources:
        return (
            "没有可用的查价源：装好 playwright 或把 GPT_BROWSER_COLLECT 打开，"
            "否则价格只能沿用上次录入的那份"
        )
    if report.rate_limited or report.refused or report.needs_login:
        parts: list[str] = []
        if report.rate_limited:
            parts.append(
                f"{' / '.join(report.rate_limited)} 搜索被限流（访问频繁），"
                "过几分钟再查一次就行——这不是没登录"
            )
        if report.refused:
            parts.append(
                f"{' / '.join(report.refused)} 拒绝自动化访问（登录也没用），只能手动录一次"
            )
        if report.needs_login:
            parts.append(
                f"{' / '.join(report.needs_login)} 还没登录：要么点「登录采集」扫码，"
                "要么在行尾「🔗」绑一条商品链接（商品详情页不用登录也能查）"
            )
        head = f"已更新 {report.collected} 条；" if report.collected else ""
        return head + "；".join(parts)
    if report.collected:
        if report.from_links:
            rest = report.collected - report.from_links
            tail = f"，另外 {rest} 条来自搜索" if rest > 0 else ""
            return f"从商品链接取到 {report.from_links} 条报价{tail}，已更新看板"
        return f"本轮取到 {report.collected} 条新报价，已更新看板"
    if report.blocked:
        return f"{report.blocked} 个站点被验证码 / 登录墙拦下，本轮没取到价"
    if report.errors:
        return f"本轮没取到价：{report.errors[0]}"
    if not report.linked:
        return (
            "本轮没有取到报价（搜索页没匹配到这几件东西）。"
            "在行尾点「🔗」把商品页地址粘进去，之后直接查那一件，比搜索稳得多"
        )
    return "本轮没有取到新报价（这几条链接没读到价格），沿用上次记录"


class RefreshService:
    """一轮行情刷新的编排。"""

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
        self._collector = collector or build_default_collector()

    async def refresh(self, *, force: bool = False) -> RefreshReport:
        """按需跑一轮。

        Args:
            force: 忽略冷却（用户手动点「立即查价」时为 True）。

        Returns:
            ``RefreshReport``：跑没跑、为什么没跑、取到多少条。
        """
        global _LAST_RUN, _LAST_CHECK_AT, _RUNNING, _LAST_NEEDS, _LAST_REFUSED, _LAST_LIMITED

        if not settings.refresh_on_open and not force:
            disabled = RefreshReport(ran=False, skipped="disabled")
            disabled.message = _describe(disabled)
            return disabled

        if _RUNNING:
            busy = RefreshReport(ran=False, skipped="busy")
            busy.message = _describe(busy)
            return busy

        cooldown = settings.refresh_cooldown_sec
        if not force and _LAST_RUN is not None and cooldown > 0:
            elapsed = time.monotonic() - _LAST_RUN
            if elapsed < cooldown:
                wait = int(cooldown - elapsed) + 1
                cooling = RefreshReport(
                    ran=False,
                    skipped="cooling",
                    wait_seconds=wait,
                    checked_at=last_check_text(),
                )
                cooling.message = _describe(cooling)
                return cooling

        _RUNNING = True
        try:
            sites = getattr(self._collector, "sites", None)
            # 没有 sites 属性的自定义采集器视为「已配置」，跑了才知道结果
            has_sources = True if sites is None else bool(sites)

            crawl = CrawlService(
                self._session, self._games, self._quotes, self._collector, self._links
            )
            started = time.perf_counter()
            result = await crawl.crawl_watchlist()
            elapsed = time.perf_counter() - started

            _LAST_RUN = time.monotonic()
            _LAST_CHECK_AT = datetime.now()
            _LAST_NEEDS = list(result.needs_login)
            _LAST_REFUSED = list(result.refused)
            _LAST_LIMITED = list(result.rate_limited)

            report = RefreshReport(
                ran=True,
                has_sources=has_sources,
                games=result.games,
                collected=result.collected,
                blocked=result.blocked,
                errors=result.errors,
                needs_login=result.needs_login,
                refused=result.refused,
                rate_limited=result.rate_limited,
                linked=result.linked,
                from_links=result.from_links,
                seconds=round(elapsed, 2),
                checked_at=_LAST_CHECK_AT.strftime("%H:%M:%S"),
            )
            report.message = _describe(report)
            logger.info(
                "行情刷新 collected=%d blocked=%d 待登录=%d 拒绝=%d 限流=%d 耗时=%.2fs",
                report.collected,
                report.blocked,
                len(report.needs_login),
                len(report.refused),
                len(report.rate_limited),
                elapsed,
            )
            return report
        finally:
            _RUNNING = False
