"""手动 / CSV 录入通道。

场景：
- 老猎人、闪金等小程序无公开接口，最稳的录入方式是「自己看到多少录多少」。
- 支持一次性批量导入 CSV，几十张卡几分钟录完。

CSV 格式（UTF-8，含表头）：
    game_name,merchant,price_yuan
    塞尔达传说 王国之泪,老猎人,285
    塞尔达传说 王国之泪,闪金电玩,290
"""

from __future__ import annotations

import csv
from pathlib import Path

from ...repositories import add_quote, list_games


def import_csv(path: str | Path) -> dict:
    """批量导入报价 CSV。

    Args:
        path: CSV 文件路径。

    Returns:
        {"imported": int, "skipped": int, "errors": [str, ...]}
    """
    path = Path(path)
    if not path.exists():
        return {"imported": 0, "skipped": 0, "errors": [f"文件不存在: {path}"]}

    # 建名字 -> id 映射，按名称匹配游戏
    name_to_id = {g["name"].strip(): g["id"] for g in list_games()}

    imported = 0
    skipped = 0
    errors: list[str] = []

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader, start=2):
            name = (row.get("game_name") or "").strip()
            merchant = (row.get("merchant") or "").strip()
            price_raw = (row.get("price_yuan") or "").strip()

            if not name or not merchant or not price_raw:
                skipped += 1
                errors.append(f"第 {i} 行字段不全，已跳过")
                continue

            gid = name_to_id.get(name)
            if gid is None:
                skipped += 1
                errors.append(f"第 {i} 行游戏不存在: {name}")
                continue

            try:
                cents = int(round(float(price_raw) * 100))
            except ValueError:
                skipped += 1
                errors.append(f"第 {i} 行价格非法: {price_raw}")
                continue

            if cents <= 0:
                skipped += 1
                errors.append(f"第 {i} 行价格非正数")
                continue

            add_quote(game_id=gid, merchant=merchant, price=cents, source="manual")
            imported += 1

    return {"imported": imported, "skipped": skipped, "errors": errors}
