"""联网补全测试。

用 ``httpx.MockTransport`` 假装三个数据源，测试不碰真网络——
既跑得快，也不会因为别人网站抽风就把 CI 弄红。
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from app.db.session import get_sessionmaker
from app.repositories import LookupRepository
from app.services.title_resolver import TitleResolver

Handler = Callable[[httpx.Request], Awaitable[httpx.Response] | httpx.Response]


@pytest.fixture
async def lookups() -> Any:
    """每个用例一个干净会话，缓存表由 conftest 建好。"""
    async with get_sessionmaker()() as session:
        yield LookupRepository(session)


def _moegirl(titles: list[str], calls: list[str] | None = None) -> Handler:
    """只让萌娘百科返回内容，其余源返回空。"""

    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request.url.host)
        if "moegirl" in request.url.host:
            return httpx.Response(200, json=["关键词", titles, [""] * len(titles), []])
        if "steampowered" in request.url.host:
            return httpx.Response(200, json={"total": 0, "items": []})
        return httpx.Response(200, json={"results": []})

    return handler


def _client(handler: Handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_fills_truncated_name(lookups: LookupRepository) -> None:
    """被截断的「黑神话」应补成「黑神话：悟空」，并过滤掉章节子页面。"""
    handler = _moegirl(["黑神话：悟空", "黑神话：悟空/头目", "黑神话：悟空/披挂"])
    async with _client(handler) as client:
        resolver = TitleResolver(lookups, client=client)
        outcome = await resolver.resolve("黑神话", truncated=True)

    assert outcome.name == "黑神话：悟空"
    assert outcome.filled is True
    assert outcome.source == "moegirl"
    assert outcome.source_label == "萌娘百科"
    assert "补全" in outcome.note
    # 子页面不该出现在候选里
    assert all("/" not in name for name in outcome.candidates)


async def test_series_name_is_not_guessed(lookups: LookupRepository) -> None:
    """「塞尔达传说」是系列名，不替他挑具体作，只给候选。"""
    handler = _moegirl(["塞尔达传说 织梦岛", "塞尔达传说 时之笛", "塞尔达传说 旷野之息"])
    async with _client(handler) as client:
        resolver = TitleResolver(lookups, client=client)
        outcome = await resolver.resolve("塞尔达传说", truncated=True)

    assert outcome.name == "塞尔达传说"
    assert outcome.filled is False
    assert len(outcome.candidates) == 3
    assert "塞尔达传说 旷野之息" in outcome.candidates


async def test_exact_match_keeps_name(lookups: LookupRepository) -> None:
    """查询词本身就是一个完整条目时不该被别的条目覆盖。"""
    handler = _moegirl(["月姬", "月姬辉夜", "月姬格斗"])
    async with _client(handler) as client:
        resolver = TitleResolver(lookups, client=client)
        outcome = await resolver.resolve("月姬", truncated=True)

    assert outcome.name == "月姬"
    assert outcome.filled is False
    assert "月姬辉夜" in outcome.candidates


async def test_network_error_degrades_silently(lookups: LookupRepository) -> None:
    """数据源挂掉时返回原名，不抛异常、不影响导入。"""

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network down", request=request)

    async with _client(boom) as client:
        resolver = TitleResolver(lookups, client=client)
        outcome = await resolver.resolve("黑神话", truncated=True)

    assert outcome.name == "黑神话"
    assert outcome.candidates == []
    assert outcome.filled is False


async def test_http_error_degrades_silently(lookups: LookupRepository) -> None:
    """数据源返回 503 也只当没查到。"""

    def unavailable(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="busy")

    async with _client(unavailable) as client:
        resolver = TitleResolver(lookups, client=client)
        outcome = await resolver.resolve("黑神话", truncated=True)

    assert outcome.name == "黑神话"


async def test_cache_skips_second_lookup(lookups: LookupRepository) -> None:
    """同一个名字第二次查直接走缓存，不再打接口。"""
    calls: list[str] = []
    handler = _moegirl(["黑神话：悟空"], calls)

    async with _client(handler) as client:
        resolver = TitleResolver(lookups, client=client)
        first = await resolver.resolve("黑神话", truncated=True)
        before = len(calls)
        second = await resolver.resolve("黑神话", truncated=True)

    assert first.name == second.name == "黑神话：悟空"
    assert len(calls) == before, "第二次应该命中缓存，不该再发请求"


async def test_offline_mode_never_requests(lookups: LookupRepository) -> None:
    """online=False 时完全不发请求。"""
    calls: list[str] = []
    handler = _moegirl(["黑神话：悟空"], calls)

    async with _client(handler) as client:
        resolver = TitleResolver(lookups, client=client, online=False)
        outcome = await resolver.resolve("黑神话", truncated=True)

    assert outcome.name == "黑神话"
    assert calls == []


async def test_long_complete_name_is_not_looked_up(lookups: LookupRepository) -> None:
    """名字又长又完整时不做无谓的请求。"""
    calls: list[str] = []
    handler = _moegirl(["塞尔达传说 王国之泪"], calls)

    async with _client(handler) as client:
        resolver = TitleResolver(lookups, client=client)
        outcome = await resolver.resolve("塞尔达传说 王国之泪")

    assert outcome.name == "塞尔达传说 王国之泪"
    assert calls == []
