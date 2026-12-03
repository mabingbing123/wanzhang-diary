"""平台开关（``enabled_platforms``）的边界测试。

现阶段只打通淘宝，另外三家要在三处同时关干净：不采集、不能绑链接、不成列。
但**库里的历史报价不能丢**——关平台只影响展示和采集，不删数据。

测试环境（``tests/conftest.py``）把白名单全开，是为了让看板聚合类用例还能覆盖
四家平台；这里负责钉住「代码里的默认值只有淘宝」以及关掉之后的实际行为。
"""

from __future__ import annotations

import pytest

from app.collectors.browser import SITES, enabled_sites
from app.collectors.links import normalize
from app.config import Settings, settings


def test_shipped_default_is_taobao_only() -> None:
    """代码里的默认值就是只开淘宝，别被测试环境的白名单骗了。"""
    field = Settings.model_fields["enabled_platforms"]
    assert field.default_factory() == ["淘宝"]


def test_board_and_merchant_follow_enabled_platforms(monkeypatch: pytest.MonkeyPatch) -> None:
    """看板列与录价下拉是同一个来源，不会各说各的。"""
    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝"])
    assert settings.board_platforms == ["淘宝"]
    assert settings.default_merchants == ["淘宝"]


def test_enabled_sites_filters_collector(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝"])
    assert [site.platform for site in enabled_sites()] == ["淘宝"]
    # 站点定义本身不能被改掉，否则以后想开回来还得改代码
    assert [site.platform for site in SITES] == ["淘宝", "京东", "拼多多", "闲鱼"]


def test_enabled_sites_ignores_unknown_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """配置里写了不存在的平台名不该炸，只是被跳过（老猎人这类回收商没有站点定义）。"""
    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝", "老猎人"])
    assert [site.platform for site in enabled_sites()] == ["淘宝"]


def test_normalize_rejects_disabled_platform() -> None:
    """关掉的平台绑链接要当场拦住，否则会存进库里却永远采不到价。"""
    with pytest.raises(ValueError, match="关闭"):
        normalize("https://item.jd.com/100012043978.html", allowed=["淘宝"])


def test_normalize_accepts_enabled_platform() -> None:
    platform, url = normalize("https://item.taobao.com/item.htm?id=1", allowed=["淘宝"])
    assert platform == "淘宝"
    assert "item.taobao.com" in url


def test_normalize_without_allowlist_is_unrestricted() -> None:
    """不传白名单就只管识别、不管开关：纯函数不背配置的责任。"""
    assert normalize("https://item.jd.com/100012043978.html")[0] == "京东"
