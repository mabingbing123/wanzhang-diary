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


def test_cookie_marks_login_accepts_goofish_unb() -> None:
    """闲鱼登录后写的是 ``unb``（用户 ID），不是淘宝那套 ``cookie2``。

    曾经的 bug：只认 cookie2/_tb_token_，用户明明登了闲鱼却被判未登录，
    整站跳过——看板上闲鱼那一列永远是「—」。
    """
    goofish = next(s for s in SITES if s.platform == "闲鱼")
    cookies = [
        {"domain": ".goofish.com", "name": "unb", "value": "2200000000000"},
        {"domain": ".goofish.com", "name": "tracknick", "value": "abc"},
    ]
    assert cookie_marks_login(cookies, goofish) is True


def test_limit_markers_are_separate_from_refuse() -> None:
    """「访问频繁」是被限流，等几分钟还能查；「系统繁忙」才是真拒绝。

    两者混在一起会让用户以为这家彻底没救，直接放弃自动查价。
    """
    jd = next(s for s in SITES if s.platform == "京东")
    pdd = next(s for s in SITES if s.platform == "拼多多")
    jd_notice = "抱歉由于访问频繁导致无法搜索，请稍后再试！"
    assert any(m in jd_notice for m in jd.limit_markers)
    assert not any(m in jd_notice for m in jd.refuse_markers)
    assert any(m in "系统繁忙，请稍后再试" for m in pdd.refuse_markers)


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


class _LinkCollector(BrowserCollector):
    """假装已绑链接：详情页取价走 _item_price，搜索一律不该被调用。"""

    def __init__(self, price: int | None) -> None:
        super().__init__(sites=SITES[:1])
        self._price = price
        self.searched = 0
        self.opened: list[str] = []

    async def _ensure_context(self):  # type: ignore[override]
        # 故意给空 cookie：证明「绑了链接就不需要登录」
        return _FakeContext([])

    async def _item_price(self, context, site, url, keyword):  # type: ignore[override]
        self.opened.append(url)
        return self._price

    async def _card_texts(self, context, site, keyword):  # type: ignore[override]
        self.searched += 1
        return []


async def test_link_wins_over_search_and_skips_login_check() -> None:
    """绑了链接就走详情页——不检查登录态，也不去碰搜索页。

    这是整个「绑链接」方案的核心收益：详情页不需要登录，搜索页才需要。
    """
    collector = _LinkCollector(price=25500)
    quotes = await collector.collect(
        "塞尔达传说 王国之泪", links={"淘宝": "https://item.taobao.com/item.htm?id=1"}
    )

    assert quotes == [CollectedQuote(merchant="淘宝", price=25500, source="link:淘宝")]
    assert collector.opened == ["https://item.taobao.com/item.htm?id=1"]
    assert collector.searched == 0
    assert collector.needs_login == set()
    assert collector.from_links == 1


async def test_link_without_price_falls_back_to_nothing_not_search() -> None:
    """绑了但这条链接读不到价：如实回报 0 条，不要再拿搜索去撞风控。"""
    collector = _LinkCollector(price=None)
    quotes = await collector.collect(
        "塞尔达传说 王国之泪", links={"淘宝": "https://item.taobao.com/item.htm?id=1"}
    )

    assert quotes == []
    assert collector.searched == 0
    assert collector.from_links == 0
    # 这套站点只配了淘宝，且淘宝走的是链接，所以不该冒出任何「去登录」提示
    assert collector.needs_login == set()
