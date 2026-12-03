"""名称清洗测试。

用例几乎全部来自一张真实的闲鱼「交易成功」截图，原始标题长这样：

    任天堂Switch游戏卡带NS 塞尔...        ¥313

清洗要同时做到三件事：剥干净噪声、认出平台、把被截断的名字补成完整译名。
"""

from __future__ import annotations

import pytest

from app.recognizers.title_cleaner import (
    clean,
    detect_platform,
    is_truncated,
    strip_noise,
)


@pytest.mark.parametrize(
    ("title", "expected_name", "expected_platform"),
    [
        # —— 真实截图里的 5 条（OCR 原文） ——
        ("任天堂Switch游戏NS月姬表线.", "月姬表线", "NS"),
        ("任天堂Switch游戏卡带NS塞尔.V", "塞尔达传说", "NS"),
        ("任天堂Switch游戏卡带NS人类..V", "人类一败涂地", "NS"),
        ("任天堂Switch游戏卡带NS深夜V", "深夜廻", "NS"),
        ("任天堂Switch游戏卡带NS三位..", "三位一体", "NS"),
        # —— 其它平台的写法 ——
        ("基本全新 红色沙漠ps5 港版首发", "红色沙漠", "PS5"),
        ("全新未拆封：Switch 动物迷城", "动物迷城", "NS"),
        ("Nintendo Switch 2 塞尔达传说 王国之泪 港版", "塞尔达传说 王国之泪", "NS2"),
        ("ps4 最后生还者 重制版 光盘", "最后生还者", "PS4"),
        ("PSV 女神异闻录4 黄金版", "女神异闻录4 黄金版", "PSV"),
    ],
)
def test_clean_returns_name_and_platform(
    title: str, expected_name: str, expected_platform: str
) -> None:
    result = clean(title)
    assert result.name == expected_name
    assert result.platform == expected_platform


def test_short_name_gets_expanded_by_alias_table() -> None:
    """「三位」这种被截到只剩两个字的，用本地别名表补成通行译名。"""
    assert clean("任天堂 游戏卡带NS三位").name == "三位一体"
    assert clean("塞尔").name == "塞尔达传说"
    assert clean("人类").name == "人类一败涂地"


def test_alias_filled_is_marked() -> None:
    """别名表补过的名字要打标记，否则前端会提示「名称可能不完整」。

    截断标记（truncated）说的只是「原标题断了」，名字补好了就不该再警告；
    两者必须分开，前端才知道该说「已补全」还是「请核对」。
    """
    filled = clean("任天堂 游戏卡带NS人类..V")
    assert filled.name == "人类一败涂地"
    assert filled.truncated is True
    assert filled.alias_filled is True

    untouched = clean("任天堂 游戏NS月姬 表线")
    assert untouched.alias_filled is False


def test_long_name_is_not_shortened_by_alias() -> None:
    """已经够长的名字不能被别名前缀压短——补全的前提是别丢信息。"""
    assert clean("任天堂 游戏NS月姬 表线").name == "月姬 表线"
    assert clean("任天堂Switch游戏NS月姬表线.").name == "月姬表线"


def test_protected_title_is_not_treated_as_noise() -> None:
    """「游戏王」不是「游戏 + 王」。"""
    assert clean("游戏王 决斗者遗产 ps5").name == "游戏王 决斗者遗产"


@pytest.mark.parametrize(
    ("title", "platform"),
    [
        ("Switch2 马力欧赛车", "NS2"),
        ("switch oled 白色", "NS"),
        ("PS5 战神 诸神黄昏", "PS5"),
        ("ps4 最后生还者", "PS4"),
        ("PSV 女神异闻录4", "PSV"),
        ("Xbox Series X 主机", "XBOX"),
        ("塞尔达传说", ""),
    ],
)
def test_detect_platform_order(title: str, platform: str) -> None:
    """NS2 必须优先于 NS，PSV 不能被当成 PC。"""
    assert detect_platform(title) == platform


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("任天堂Switch游戏卡带NS 塞尔...", True),
        ("任天堂Switch游戏卡带NS 塞尔…", True),
        ("任天堂 游戏卡带NS 塞尔.V", True),
        ("任天堂 游戏卡带NS深夜V", True),
        ("任天堂Switch游戏NS月姬表线.", False),
        ("全新未拆封：Switch 动物迷城", False),
        ("PS5 DualSense 手柄", False),
    ],
)
def test_is_truncated(title: str, expected: bool) -> None:
    assert is_truncated(title) is expected


def test_strip_noise_removes_prefix_and_suffix() -> None:
    assert strip_noise("二手 任天堂Switch游戏卡带 塞尔达传说 港版首发") == "塞尔达传说"
    assert strip_noise("全新未拆封 Switch 动物迷城 简体中文") == "动物迷城"


def test_clean_keeps_name_when_everything_is_noise() -> None:
    """整条标题都是噪声（没写游戏名）时不要凭空造一个名字出来。"""
    assert clean("任天堂Switch游戏卡带 二手 港版").name == ""
