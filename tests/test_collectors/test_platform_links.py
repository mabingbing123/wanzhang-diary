"""商品链接识别的纯函数测试。

这层逻辑决定「用户粘进来的东西能不能绑、绑到哪个平台」，
粘错、粘搜索页都会当场被拦下，所以值得单独钉住。
"""

from __future__ import annotations

import pytest

from app.collectors.links import (
    detect_platform,
    extract_item_id,
    extract_url,
    looks_like_search_page,
    normalize,
)


def test_detect_platform_by_domain() -> None:
    assert detect_platform("https://item.taobao.com/item.htm?id=123") == "淘宝"
    assert detect_platform("https://detail.tmall.com/item.htm?id=123") == "淘宝"
    assert detect_platform("https://item.jd.com/100012043978.html") == "京东"
    assert detect_platform("https://mobile.yangkeduo.com/goods.html?goods_id=9") == "拼多多"
    assert detect_platform("https://www.goofish.com/item?id=88") == "闲鱼"
    assert detect_platform("https://www.example.com/p/1") is None


def test_goofish_legacy_domain_is_not_taobao() -> None:
    """``2.taobao.com`` 是闲鱼老域名，必须判成闲鱼，别归到淘宝去。"""
    assert detect_platform("https://2.taobao.com/item.htm?id=1") == "闲鱼"


def test_extract_url_from_share_text() -> None:
    """手机「分享 → 复制链接」带给一堆说明文字，要能把链接抠出来。"""
    text = (
        "【闲鱼】塞尔达传说 王国之泪 卡带 点击链接直接打开 "
        "https://www.goofish.com/item?id=999 复制打开"
    )
    assert extract_url(text) == "https://www.goofish.com/item?id=999"


def test_extract_url_without_scheme() -> None:
    assert extract_url("item.jd.com/100012043978.html") == "https://item.jd.com/100012043978.html"
    assert extract_url("这不是链接") is None


def test_search_page_is_rejected() -> None:
    """搜索页正是风控最狠的地方，绑它等于没绑，必须拦住并教用户怎么拿链接。"""
    assert looks_like_search_page("https://s.taobao.com/search?q=塞尔达") is True
    assert looks_like_search_page("https://search.jd.com/Search?keyword=塞尔达") is True
    assert looks_like_search_page("https://mobile.yangkeduo.com/search_result.html?search_key=x")

    with pytest.raises(ValueError, match="搜索结果页"):
        normalize("https://s.taobao.com/search?q=塞尔达")


def test_normalize_returns_platform_and_url() -> None:
    platform, url = normalize("https://item.jd.com/100012043978.html")
    assert platform == "京东"
    assert url.endswith("100012043978.html")


def test_normalize_rejects_unknown_site() -> None:
    with pytest.raises(ValueError, match="认不出平台"):
        normalize("https://www.bilibili.com/video/BV1xx")


def test_normalize_rejects_platform_mismatch() -> None:
    """用户选了淘宝却粘了京东链接：要明说，不能默默绑到错的平台。"""
    with pytest.raises(ValueError, match="看起来是「京东」"):
        normalize("https://item.jd.com/100012043978.html", platform="淘宝")


def test_extract_item_id_from_each_platform() -> None:
    assert extract_item_id("https://item.taobao.com/item.htm?id=654321") == "654321"
    assert extract_item_id("https://item.jd.com/100012043978.html") == "100012043978"
    assert extract_item_id("https://www.goofish.com/item?id=88") == "88"
    assert extract_item_id("https://mobile.yangkeduo.com/goods.html?goods_id=777") == "777"
    assert extract_item_id("https://item.jd.com/abc.html") is None
