"""SQLite 初始化与连接管理。

用标准库 sqlite3，零额外依赖、单文件、便于备份。
所有金额字段单位为「分」（整数），避免浮点误差。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    platform      TEXT    NOT NULL DEFAULT '',
    category      TEXT    NOT NULL DEFAULT 'cartridge',  -- cartridge | console | device
    cost_price    INTEGER NOT NULL DEFAULT 0,            -- 成本，分
    purchase_date TEXT,
    note          TEXT,
    watch         INTEGER NOT NULL DEFAULT 1,            -- 1 关注/考虑出手
    created_at    TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS quotes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id    INTEGER NOT NULL,
    merchant   TEXT    NOT NULL,
    price      INTEGER NOT NULL,                          -- 报价，分
    source     TEXT    NOT NULL DEFAULT 'manual',         -- manual | crawl
    quote_date TEXT    NOT NULL,                          -- 该报价的日期 YYYY-MM-DD
    created_at TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_quotes_game
    ON quotes(game_id, merchant, created_at);
"""


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """获取数据库连接（上下文管理，自动提交/关闭）。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """建表（幂等，可重复执行）。"""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
