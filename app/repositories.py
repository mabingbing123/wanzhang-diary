"""数据访问层：封装 games / quotes 两表的读写。

只做 SQL，不做业务判断，业务逻辑放 services。
"""

from __future__ import annotations

from datetime import date

from .db import get_conn


# ---------------- games ----------------

def list_games() -> list[dict]:
    """返回全部资产（按创建时间倒序）。"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM games ORDER BY created_at DESC, id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_game(game_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    return dict(row) if row else None


def create_game(
    *,
    name: str,
    platform: str = "",
    category: str = "cartridge",
    cost_price: int = 0,
    purchase_date: str | None = None,
    note: str | None = None,
    watch: int = 1,
) -> int:
    """新建资产，返回自增 id。"""
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO games (name, platform, category, cost_price,
                                  purchase_date, note, watch)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (name, platform, category, cost_price, purchase_date, note, watch),
        )
        return int(cur.lastrowid)


def update_game(game_id: int, fields: dict) -> None:
    """按需更新字段（白名单，避免注入任意列）。"""
    allowed = {"name", "platform", "category", "cost_price",
               "purchase_date", "note", "watch"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return
    cols = ", ".join(f"{k} = ?" for k in sets)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE games SET {cols} WHERE id = ?", (*sets.values(), game_id)
        )


def delete_game(game_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM games WHERE id = ?", (game_id,))


# ---------------- quotes ----------------

def add_quote(
    *,
    game_id: int,
    merchant: str,
    price: int,
    source: str = "manual",
    quote_date: str | None = None,
) -> int:
    """新增一条报价记录。"""
    qd = quote_date or date.today().isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO quotes (game_id, merchant, price, source, quote_date)
               VALUES (?, ?, ?, ?, ?)""",
            (game_id, merchant, price, source, qd),
        )
        return int(cur.lastrowid)


def latest_quotes_all() -> dict[int, dict[str, dict]]:
    """一次性取出所有游戏的最新报价。

    Returns:
        { game_id: { merchant: {"price": int, "quote_date": str, "source": str} } }
        每个 (game_id, merchant) 只保留 created_at 最新的一条。
    """
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT q.game_id, q.merchant, q.price, q.source, q.quote_date
               FROM quotes q
               JOIN (
                   SELECT game_id, merchant, MAX(created_at) AS mx
                   FROM quotes
                   GROUP BY game_id, merchant
               ) t
               ON q.game_id = t.game_id
              AND q.merchant = t.merchant
              AND q.created_at = t.mx
            """
        ).fetchall()

    result: dict[int, dict[str, dict]] = {}
    for r in rows:
        result.setdefault(r["game_id"], {})[r["merchant"]] = {
            "price": r["price"],
            "quote_date": r["quote_date"],
            "source": r["source"],
        }
    return result


def quote_dates_all() -> dict[int, dict[str, str]]:
    """返回每个 (game_id, merchant) 最新一条报价的创建时间，用于计算时效。"""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT q.game_id, q.merchant, q.created_at
               FROM quotes q
               JOIN (
                   SELECT game_id, merchant, MAX(created_at) AS mx
                   FROM quotes GROUP BY game_id, merchant
               ) t
               ON q.game_id = t.game_id AND q.merchant = t.merchant
              AND q.created_at = t.mx
            """
        ).fetchall()
    out: dict[int, dict[str, str]] = {}
    for r in rows:
        out.setdefault(r["game_id"], {})[r["merchant"]] = r["created_at"]
    return out
