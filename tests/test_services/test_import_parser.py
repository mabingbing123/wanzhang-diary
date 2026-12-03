"""解析器单元测试。

用例里的坐标是照着真实闲鱼截图（1280×2560）等比缩放来的，
覆盖三种真实会踩到的坑：
- 价格被 OCR 认成 ``¥248.db``
- 标题被 ``…`` 截断、右边缘压到价格上
- 标题和价格黏在同一行
"""

from __future__ import annotations

from app.recognizers.base import OcrLine, OcrResult
from app.recognizers.text_parser import (
    _cents,
    classify,
    detect_platform,
    extract_prices,
    parse_items,
)

WIDTH = 1000


def line(text: str, x0: float, y0: float, x1: float, y1: float | None = None) -> OcrLine:
    return OcrLine(text=text, x0=x0, y0=y0, x1=x1, y1=(y0 + 40 if y1 is None else y1))


def sample_result() -> OcrResult:
    """一张「闲鱼买到的宝贝」列表截图。"""
    lines = [
        line("全部", 40, 10, 90, 40),
        # 第 1 件：主机（含配件，但主体是掌机）
        line("索尼PS5Portal串流掌机港版", 250, 100, 640, 140),
        line("￥1150.00", 800, 96, 960, 136),
        line("+DOBE硬壳收纳包无", 248, 165, 600, 205),
        line("更多", 40, 400, 100, 440),
        # 第 2 件：游戏，价格被认成 db
        line("阿哒哒哒哒哒", 165, 540, 340, 570),
        line("基本全新红色沙漠ps5港版首发", 250, 630, 760, 670),
        line("¥248.db", 810, 626, 962, 666),
        line("Day One Edit", 252, 700, 470, 740),
        # 第 3 件：虚拟商品（应被过滤），标题右边缘压到价格
        line("超级会员1天", 40, 900, 200, 930),
        line("百度网盘Svip日卡支持极速下载倍", 250, 930, 830, 970),
        line("¥3.28", 800, 925, 962, 965),
        line("10分钟发货", 250, 1000, 400, 1030),
        # 第 4 件：游戏，标题被截断
        line("全新未拆封：Switch动物迷城", 250, 1150, 720, 1190),
        line("¥358.00", 810, 1146, 962, 1186),
    ]
    return OcrResult(lines=tuple(lines), width=WIDTH, height=1400, engine="fake")


def test_parse_real_screenshot() -> None:
    items = parse_items(sample_result())

    assert len(items) == 4

    console = items[0]
    assert console.platform == "PS5"
    assert console.category == "console"
    assert console.keep is True
    assert console.cost_price == 115000
    # 第二行标题被正确接到第一行后面
    assert "DOBE硬壳收纳包" in console.raw_title

    game = items[1]
    assert game.name.startswith("红色沙漠")
    assert game.platform == "PS5"
    assert game.category == "cartridge"
    assert game.keep is True
    assert game.cost_price == 24800  # ¥248.db → 248.00，不臆造小数
    assert game.confidence >= 0.9

    virtual = items[2]
    assert virtual.keep is False
    assert "虚拟商品" in (virtual.reason or "")
    assert virtual.cost_price == 328

    animal = items[3]
    assert animal.platform == "NS"
    assert animal.keep is True
    assert animal.cost_price == 35800
    assert "全新未拆封" not in animal.name  # 成色前缀已去掉
    assert "Switch" not in animal.name  # 平台代号已摘出


def test_extract_prices_skips_left_side_amount() -> None:
    """正文里的金额（在左半边）不该被当成列表价格。"""
    result = OcrResult(
        lines=(
            line("原价 ¥299 现价 ¥199", 100, 100, 480, 140),
            line("某游戏 港版", 250, 300, 600, 340),
            line("¥150.00", 820, 296, 960, 336),
        ),
        width=WIDTH,
        height=800,
        engine="fake",
    )
    events = extract_prices(result)
    assert [event.cents for event in events] == [15000]


def test_extract_prices_handles_comma_and_symbols() -> None:
    result = OcrResult(
        lines=(line("￥1,150.00", 800, 100, 960, 140),),
        width=WIDTH,
        height=200,
        engine="fake",
    )
    assert extract_prices(result)[0].cents == 115000


def test_no_price_returns_empty() -> None:
    result = OcrResult(
        lines=(line("塞尔达传说 王国之泪", 250, 100, 600, 140),),
        width=WIDTH,
        height=200,
        engine="fake",
    )
    assert parse_items(result) == []


def test_cents_boundaries() -> None:
    assert _cents("1150.00") == 115000
    assert _cents("1,150.00") == 115000
    assert _cents("248.db") == 24800
    assert _cents("248") == 24800
    assert _cents("3.2") == 320
    assert _cents("0.00") is None
    assert _cents("99999999") is None  # 超范围，多半认错了
    assert _cents("abc") is None


def test_detect_platform_order() -> None:
    assert detect_platform("Switch2 马力欧赛车") == "NS2"
    assert detect_platform("switch oled 白色") == "NS"
    assert detect_platform("PS5 战神 诸神黄昏") == "PS5"
    assert detect_platform("ps4 最后生还者") == "PS4"
    assert detect_platform("Xbox Series X 主机") == "XBOX"
    assert detect_platform("塞尔达传说") == ""


def test_classify_rules() -> None:
    assert classify("PS5 双人成行 光盘", "PS5") == ("cartridge", True, None)

    category, keep, reason = classify("百度网盘Svip日卡", "")
    assert (category, keep) == ("device", False)
    assert "虚拟商品" in (reason or "")

    category, keep, reason = classify("NS 卡带 收纳包 保护壳", "")
    assert keep is False and "配件" in (reason or "")

    category, keep, _ = classify("PS5 DualSense 手柄", "PS5")
    assert (category, keep) == ("device", True)

    category, keep, _ = classify("Switch OLED 主机", "NS")
    assert (category, keep) == ("console", True)
