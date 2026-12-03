"""业务逻辑：把资产 + 报价组装成看板数据，并计算盈亏与时效。"""

from __future__ import annotations

from datetime import datetime

from ..config import FRESH_DAYS, STALE_DAYS
from ..repositories import (
    latest_quotes_all,
    list_games,
    quote_dates_all,
)


def _days_since(created_at: str) -> int:
    """由 'YYYY-MM-DD HH:MM:SS' 计算距今多少天（向下取整）。"""
    try:
        dt = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return 999
    return max((datetime.now() - dt).days, 0)


def _freshness(days: int) -> str:
    if days <= FRESH_DAYS:
        return "fresh"
    if days <= STALE_DAYS:
        return "normal"
    return "stale"


def build_board() -> dict:
    """组装看板数据。

    Returns:
        {
          "rows": [...],           # 每张资产一行
          "summary": {...},        # 汇总
          "merchants": [...],      # 出现过的商家（用于动态列）
        }
    """
    games = list_games()
    latest = latest_quotes_all()
    created = quote_dates_all()

    rows: list[dict] = []
    merchant_set: set[str] = set()

    total_cost = 0
    total_best = 0

    for g in games:
        gid = g["id"]
        quotes = latest.get(gid, {})
        ctimes = created.get(gid, {})

        best_merchant = None
        best_price = None
        best_days = 999

        q_out: dict[str, dict] = {}
        for merchant, q in quotes.items():
            merchant_set.add(merchant)
            days = _days_since(ctimes.get(merchant, ""))
            q_out[merchant] = {
                "price": q["price"],
                "quote_date": q["quote_date"],
                "source": q["source"],
                "days": days,
                "freshness": _freshness(days),
            }
            if best_price is None or q["price"] > best_price:
                best_price = q["price"]
                best_merchant = merchant
                best_days = days

        cost = g["cost_price"]
        profit = None
        profit_rate = None
        if best_price is not None:
            profit = best_price - cost
            profit_rate = round(profit / cost * 100, 1) if cost else None

        total_cost += cost
        if best_price is not None:
            total_best += best_price

        rows.append(
            {
                "id": gid,
                "name": g["name"],
                "platform": g["platform"],
                "category": g["category"],
                "cost_price": cost,
                "purchase_date": g["purchase_date"],
                "note": g.get("note"),
                "watch": g["watch"],
                "quotes": q_out,
                "best_merchant": best_merchant,
                "best_price": best_price,
                "profit": profit,
                "profit_rate": profit_rate,
                "days": best_days,
                "freshness": _freshness(best_days),
            }
        )

    total_profit = total_best - total_cost
    summary = {
        "count": len(rows),
        "total_cost": total_cost,
        "total_best": total_best,
        "total_profit": total_profit,
        "total_profit_rate": round(total_profit / total_cost * 100, 1)
        if total_cost
        else None,
        "stale_count": sum(1 for r in rows if r["freshness"] == "stale"),
    }

    # 商家列排序：先按预置顺序，再把额外出现的追加在后
    from ..config import DEFAULT_MERCHANTS

    ordered = [m for m in DEFAULT_MERCHANTS if m in merchant_set]
    ordered += [m for m in sorted(merchant_set) if m not in ordered]

    return {"rows": rows, "summary": summary, "merchants": ordered}
