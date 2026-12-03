"""Pydantic v2 schemas（请求 / 响应契约）。"""

from .board import BoardData, BoardRow, BoardSummary, QuoteCell
from .crawl import CrawlResult
from .game import GameCreate, GameOut, GameUpdate
from .quote import QuoteCreate, QuoteOut

__all__ = [
    "BoardData",
    "BoardRow",
    "BoardSummary",
    "QuoteCell",
    "CrawlResult",
    "GameCreate",
    "GameUpdate",
    "GameOut",
    "QuoteCreate",
    "QuoteOut",
]
