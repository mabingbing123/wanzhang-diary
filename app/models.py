"""领域模型（dataclass，仅用于类型标注与内部传递）。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Game:
    id: int
    name: str
    platform: str
    category: str
    cost_price: int
    purchase_date: str | None
    note: str | None
    watch: int
    created_at: str


@dataclass
class Quote:
    id: int
    game_id: int
    merchant: str
    price: int
    source: str
    quote_date: str
    created_at: str
