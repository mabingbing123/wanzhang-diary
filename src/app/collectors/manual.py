"""CSV 批量导入：只做解析，不碰数据库。

场景：老猎人、闪金等小程序没有公开接口，最稳的方式是「自己看到多少录多少」，
而几十张卡逐个点太慢——导出成 CSV 一次导入。

CSV 格式（UTF-8，含表头，价格单位为元）：:

    game_name,merchant,price_yuan
    塞尔达传说 王国之泪,老猎人,285
    塞尔达传说 王国之泪,闪金电玩,290
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class CsvQuoteRow:
    """解析后的一行报价（价格已转成分）。"""

    game_name: str
    merchant: str
    price: int


@dataclass(slots=True)
class CsvParseResult:
    """CSV 解析结果。"""

    rows: list[CsvQuoteRow] = field(default_factory=list)
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


def parse_quotes_csv(path: str | Path) -> CsvParseResult:
    """解析报价 CSV。

    Args:
        path: CSV 文件路径。

    Returns:
        ``CsvParseResult``：成功解析的行 + 跳过条数 + 逐行错误说明。
        解析失败的行不会静默丢弃，一定在 ``errors`` 里留痕。

    Raises:
        不抛异常：文件读取失败会以 ``errors`` 形式返回，便于批量导入时汇总展示。
    """
    result = CsvParseResult()
    file_path = Path(path)
    if not file_path.exists():
        result.errors.append(f"文件不存在: {file_path}")
        return result

    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for line_no, raw in enumerate(csv.DictReader(handle), start=2):
            game_name = (raw.get("game_name") or "").strip()
            merchant = (raw.get("merchant") or "").strip()
            price_raw = (raw.get("price_yuan") or "").strip()

            if not game_name or not merchant or not price_raw:
                result.skipped += 1
                result.errors.append(f"第 {line_no} 行字段不全，已跳过")
                continue

            try:
                cents = int(round(float(price_raw) * 100))
            except ValueError:
                result.skipped += 1
                result.errors.append(f"第 {line_no} 行价格非法: {price_raw}")
                continue

            if cents <= 0:
                result.skipped += 1
                result.errors.append(f"第 {line_no} 行价格非正数: {price_raw}")
                continue

            result.rows.append(CsvQuoteRow(game_name=game_name, merchant=merchant, price=cents))
    return result
