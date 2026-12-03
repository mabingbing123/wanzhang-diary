"""Pydantic v2 schemas（请求 / 响应契约）。"""

from .board import BoardData, BoardRow, BoardSummary, QuoteCell
from .crawl import CrawlResult
from .game import Category, GameCreate, GameOut, GameUpdate
from .import_asset import ImportAnalysis, ImportConfirmRequest, ImportConfirmResult, RecognizedItem
from .quote import QuoteCreate, QuoteOut

__all__ = [
    "BoardData",
    "BoardRow",
    "BoardSummary",
    "Category",
    "QuoteCell",
    "CrawlResult",
    "GameCreate",
    "GameUpdate",
    "GameOut",
    "ImportAnalysis",
    "ImportConfirmRequest",
    "ImportConfirmResult",
    "RecognizedItem",
    "QuoteCreate",
    "QuoteOut",
]
