"""「打开页面就查一轮行情」的接口测试。

三件必须守住的事：
1. 没配采集源时**不许假装查过**——要明确回报 ``has_sources=False``；
2. 连点不能把站点打疼——冷却期内返回 ``cooling``，``force=true`` 才能绕过；
3. 真取到价时要入库，并且看板的均价 / 最低价 / 盈亏跟着变。
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio

from app.collectors import BaseCollector, CollectedQuote
from app.db.session import get_sessionmaker
from app.repositories import GameRepository, QuoteRepository
from app.services import RefreshService


@pytest.fixture(autouse=True)
def reset_refresh_state() -> AsyncIterator[None]:
    """冷却与「正在跑」是进程级状态，用例之间必须清干净。"""
    from app.services import refresh_service as module

    module._RUNNING = False
    module._LAST_RUN = None
    module._LAST_CHECK_AT = None
    module._LAST_NEEDS = []
    yield
    module._RUNNING = False
    module._LAST_RUN = None
    module._LAST_CHECK_AT = None


class FakeCollector(BaseCollector):
    """假装配了一个站点的采集器，用来验证「真取到价」这条路径。"""

    name = "fake"

    def __init__(self) -> None:
        self.sites = ["fake-site"]  # 非空即视为「已配置采集源」
        self.calls: list[str] = []

    async def collect(
        self, keyword: str, links: dict[str, str] | None = None
    ) -> list[CollectedQuote]:
        self.calls.append(keyword)
        return [
            CollectedQuote(merchant="淘宝", price=26000),
            CollectedQuote(merchant="闲鱼", price=27000),
        ]


@pytest_asyncio.fixture
async def refresh_service() -> AsyncIterator[RefreshService]:
    async with get_sessionmaker()() as session:
        yield RefreshService(session, GameRepository(session), QuoteRepository(session))


async def test_refresh_without_sources_reports_honestly(client) -> None:
    """默认没有采集源：这一轮照跑，但必须说清「没配源、用的是旧价」。"""
    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})

    resp = await client.post("/api/v1/board/refresh")
    assert resp.status_code == 200
    data = resp.json()

    assert data["ran"] is True
    assert data["has_sources"] is False
    assert data["collected"] == 0
    assert data["blocked"] == 0
    assert "没有可用的查价源" in data["message"]
    assert data["checked_at"]  # 界面上要显示「上次 HH:MM:SS」，必须有值


async def test_refresh_is_cooled_down(client) -> None:
    """连点：第二轮直接回 cooling，还告诉差几秒。"""
    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})

    first = (await client.post("/api/v1/board/refresh")).json()
    assert first["ran"] is True

    second = (await client.post("/api/v1/board/refresh")).json()
    assert second["ran"] is False
    assert second["skipped"] == "cooling"
    assert second["wait_seconds"] > 0


async def test_force_bypasses_cooldown(client) -> None:
    """手动点「立即查价」应该能插队，不受冷却限制。"""
    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})

    await client.post("/api/v1/board/refresh")
    forced = (await client.post("/api/v1/board/refresh?force=true")).json()
    assert forced["ran"] is True


async def test_refresh_stores_quotes_and_board_follows(client) -> None:
    """真取到价时：入库 → 看板均价 265、最低 260（淘宝）、盈亏按最低算。"""
    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})

    collector = FakeCollector()
    async with get_sessionmaker()() as session:
        service = RefreshService(
            session, GameRepository(session), QuoteRepository(session), collector
        )
        report = await service.refresh(force=True)

    assert report.ran is True
    assert report.has_sources is True
    assert report.collected == 2
    assert collector.calls == ["塞尔达"]

    board = (await client.get("/api/v1/board")).json()
    row = board["rows"][0]
    assert row["quotes"]["淘宝"]["price"] == 26000
    assert row["quotes"]["闲鱼"]["price"] == 27000
    assert row["avg_price"] == 26500
    assert row["low_price"] == 26000
    assert row["low_merchant"] == "淘宝"
    assert row["profit"] == -6800
    # 页面上「上次查价」要能读到这一轮的时间
    assert board["last_check"] == report.checked_at


async def test_busy_when_another_round_is_running(client) -> None:
    """上一轮还没跑完时，新请求不叠加，直接回 busy。"""
    from app.services import refresh_service as module

    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})
    module._RUNNING = True

    data = (await client.post("/api/v1/board/refresh")).json()
    assert data["ran"] is False
    assert data["skipped"] == "busy"


async def test_refused_site_is_reported_as_manual_only(client) -> None:
    """站点风控拒绝（如拼多多「系统繁忙」）：别让用户以为是没登录。"""
    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})

    class RefusedCollector(FakeCollector):
        def __init__(self) -> None:
            super().__init__()
            self.refused = {"拼多多"}

        async def collect(
            self, keyword: str, links: dict[str, str] | None = None
        ) -> list[CollectedQuote]:
            self.calls.append(keyword)
            return []

    async with get_sessionmaker()() as session:
        service = RefreshService(
            session, GameRepository(session), QuoteRepository(session), RefusedCollector()
        )
        report = await service.refresh(force=True)

    assert report.refused == ["拼多多"]
    assert report.needs_login == []
    assert "拼多多" in report.message
    assert "手动录" in report.message


async def test_missing_login_is_surfaced_in_message(client) -> None:
    """采集器没登录态时：不许说「查过了」，要指名道姓让用户去登录。"""
    await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})

    class NoLoginCollector(FakeCollector):
        def __init__(self) -> None:
            super().__init__()
            self.needs_login = {"拼多多", "闲鱼"}

        async def collect(
            self, keyword: str, links: dict[str, str] | None = None
        ) -> list[CollectedQuote]:
            self.calls.append(keyword)
            return []

    async with get_sessionmaker()() as session:
        service = RefreshService(
            session, GameRepository(session), QuoteRepository(session), NoLoginCollector()
        )
        report = await service.refresh(force=True)

    assert report.has_sources is True
    assert report.collected == 0
    assert report.needs_login == ["拼多多", "闲鱼"]
    assert "登录采集" in report.message
    assert "拼多多" in report.message


async def test_bound_link_is_queried_and_reported(client) -> None:
    """绑了商品链接：采集器拿到的是链接而不是只有名字，且状态条说明价来自链接。"""
    from app.repositories import GameLinkRepository

    created = (
        await client.post("/api/v1/games", json={"name": "塞尔达", "cost_price": 32800})
    ).json()
    await client.put(
        f"/api/v1/games/{created['id']}/links",
        json={"url": "https://item.jd.com/100012043978.html"},
    )

    class LinkCollector(FakeCollector):
        def __init__(self) -> None:
            super().__init__()
            self.seen: dict[str, str] = {}
            self.from_links = 0

        async def collect(
            self, keyword: str, links: dict[str, str] | None = None
        ) -> list[CollectedQuote]:
            self.calls.append(keyword)
            self.seen = dict(links or {})
            self.from_links = len(self.seen)
            return [
                CollectedQuote(merchant="京东", price=25000, source="link:京东")
                for _ in self.seen.values()
            ]

    collector = LinkCollector()
    async with get_sessionmaker()() as session:
        service = RefreshService(
            session,
            GameRepository(session),
            QuoteRepository(session),
            collector,
            GameLinkRepository(session),
        )
        report = await service.refresh(force=True)

    # 采集器确实收到了这条链接，而不是只拿到游戏名去搜
    assert collector.seen == {"京东": "https://item.jd.com/100012043978.html"}
    assert report.linked == 1
    assert report.from_links == 1
    assert report.collected == 1
    assert "商品链接" in report.message

    board = (await client.get("/api/v1/board")).json()
    row = board["rows"][0]
    assert row["quotes"]["京东"]["price"] == 25000
