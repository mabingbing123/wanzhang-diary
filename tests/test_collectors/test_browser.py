"""浏览器采集器的纯逻辑测试。

只测「不碰网络」的部分：价格解析、标题匹配、噪声过滤、登录态缺失的回报。
真浏览器的行为需要 GUI + 登录态，靠人自己点一次「登录采集」验证，不进用例。
"""

from __future__ import annotations

import pytest

from app.collectors import BrowserCollector, CollectedQuote
from app.collectors.browser import (
    SITES,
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


def test_pick_price_returns_none_without_match() -> None:
    assert pick_price(["Xbox 手柄 ¥399"], "塞尔达传说 王国之泪") is None


def test_sites_cover_four_platforms() -> None:
    assert [s.platform for s in SITES] == ["淘宝", "京东", "拼多多", "闲鱼"]
    assert all("{kw}" in s.search_url for s in SITES)


class _NoLoginCollector(BrowserCollector):
    """不真开浏览器：假装登录态全丢了。"""

    async def _ensure_context(self):  # type: ignore[override]
        return object()

    async def _is_logged_in(self, context, site) -> bool:  # type: ignore[override]
        return False


class _LoggedInCollector(BrowserCollector):
    """不真开浏览器：假装已登录，卡片文本由用例给定。"""

    def __init__(self, cards: list[str]) -> None:
        super().__init__(sites=SITES[:1])
        self._cards = cards

    async def _ensure_context(self):  # type: ignore[override]
        return object()

    async def _is_logged_in(self, context, site) -> bool:  # type: ignore[override]
        return True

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
