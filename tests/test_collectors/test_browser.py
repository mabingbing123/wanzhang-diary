"""浏览器采集器的纯逻辑测试。

只测「不碰网络」的部分：价格解析、标题匹配、噪声过滤、登录态缺失的回报。
真浏览器的行为需要 GUI + 登录态，靠人自己点一次「登录采集」验证，不进用例。
"""

from __future__ import annotations

import pytest

from app.collectors import BrowserCollector, CollectedQuote
from app.collectors.browser import (
    SITES,
    cookie_marks_login,
    has_price_marker,
    match_keyword,
    parse_price_cents,
    pick_price,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("¥285", 28500),
        ("285.00", 28500),
        ("1,299", 129900),
        ("券后168", 16800),
        ("1.2万", 1200000),
        ("月销 300 件", None),  # 只有一个 >100000 的数，视为噪声
        ("", None),
        ("暂无报价", None),
    ],
)
def test_parse_price_cents(text: str, expected: int | None) -> None:
    assert parse_price_cents(text) == expected


def test_match_keyword_accepts_suffixed_title() -> None:
    assert match_keyword("塞尔达传说 王国之泪 中文 现货 包邮", "塞尔达传说 王国之泪")
    # 标题里插了别名也不该漏
    assert match_keyword("塞尔达传说：王国之泪 卡带", "塞尔达传说王国之泪")


def test_match_keyword_rejects_unrelated_card() -> None:
    assert not match_keyword("Switch 通用 屏幕贴膜 高清防指纹", "塞尔达传说 王国之泪")


def test_pick_price_takes_lowest_but_drops_noise() -> None:
    cards = [
        "塞尔达传说 王国之泪 中文 ¥268",
        "塞尔达传说 王国之泪 二手 ¥249",
        "塞尔达传说 王国之泪 保护壳 ¥19",  # 配件，必须剔除
        "PS5 手柄 ￥399",  # 不是这件东西
    ]
    assert pick_price(cards, "塞尔达传说 王国之泪") == 24900


def test_has_price_marker_filters_filter_bars() -> None:
    """闲鱼没加载完时 div[class*=item] 会命中筛选栏，必须靠价格记号剔掉。"""
    assert has_price_marker("塞尔达传说 王国之泪 ¥268")
    assert has_price_marker("券后 249 元")
    assert not has_price_marker("综合最近活跃距离最近信用排序")
    assert not has_price_marker("")


def test_pick_price_returns_none_without_match() -> None:
    assert pick_price(["Xbox 手柄 ¥399"], "塞尔达传说 王国之泪") is None


def test_sites_cover_four_platforms() -> None:
    assert [s.platform for s in SITES] == ["淘宝", "京东", "拼多多", "闲鱼"]
    assert all("{kw}" in s.search_url for s in SITES)


def test_cookie_marks_login_handles_host_only_cookie() -> None:
    """拼多多的 PDDAccessToken 是 host-only，只挂在 mobile.yangkeduo.com 上。

    曾经的 bug：按 ``https://yangkeduo.com/`` 去查 cookie 一条都查不到，
    把已登录误判成未登录，整轮查价直接短路（用户登录了却「数据没更新」）。
    """
    cookies = [
        {"domain": "mobile.yangkeduo.com", "name": "PDDAccessToken", "value": "abc"},
        {"domain": ".taobao.com", "name": "cna", "value": "noise"},
    ]
    pdd = next(s for s in SITES if s.platform == "拼多多")
    taobao = next(s for s in SITES if s.platform == "淘宝")
    assert cookie_marks_login(cookies, pdd) is True
    assert cookie_marks_login(cookies, taobao) is False


def test_cookie_marks_login_ignores_empty_value() -> None:
    pdd = next(s for s in SITES if s.platform == "拼多多")
    cookies = [{"domain": ".yangkeduo.com", "name": "PDDAccessToken", "value": ""}]
    assert cookie_marks_login(cookies, pdd) is False


class _FakeContext:
    """只提供 collect 用到的那一个方法。"""

    def __init__(self, cookies: list[dict]) -> None:
        self._cookies = cookies

    async def cookies(self) -> list[dict]:
        return self._cookies


class _NoLoginCollector(BrowserCollector):
    """不真开浏览器：一个登录 cookie 都没有。"""

    async def _ensure_context(self):  # type: ignore[override]
        return _FakeContext([])


class _LoggedInCollector(BrowserCollector):
    """不真开浏览器：假装淘宝已登录，卡片文本由用例给定。"""

    def __init__(self, cards: list[str]) -> None:
        super().__init__(sites=SITES[:1])
        self._cards = cards

    async def _ensure_context(self):  # type: ignore[override]
        return _FakeContext([{"domain": ".taobao.com", "name": "cookie2", "value": "ok"}])

    async def _card_texts(self, context, site, keyword):  # type: ignore[override]
        return self._cards


async def test_missing_login_is_reported_not_swallowed() -> None:
    collector = _NoLoginCollector()
    quotes = await collector.collect("塞尔达传说 王国之泪")

    assert quotes == []
    assert collector.needs_login == {"淘宝", "京东", "拼多多", "闲鱼"}


async def test_logged_in_returns_lowest_quote() -> None:
    collector = _LoggedInCollector(["塞尔达传说 王国之泪 ¥268", "塞尔达传说 王国之泪 中文 ¥255"])
    quotes = await collector.collect("塞尔达传说 王国之泪")

    assert quotes == [
        CollectedQuote(merchant="淘宝", price=25500, source="browser:淘宝"),
    ]
