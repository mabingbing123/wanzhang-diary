"""Pydantic v2 schemas（请求 / 响应契约）。"""

from .board import BoardData, BoardRow, BoardSummary, QuoteCell
from .browser import LoginLaunch
from .crawl import CrawlResult
from .game import Category, GameCreate, GameOut, GameUpdate
from .import_asset import (
    CATEGORY_LABELS,
    ImportAnalysis,
    ImportConfirmRequest,
    ImportConfirmResult,
    RecognizedItem,
    TitleResolveRequest,
    TitleResolveResponse,
)
from .quote import QuoteCreate, QuoteOut
from .refresh import RefreshReport

__all__ = [
    "CATEGORY_LABELS",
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
    "LoginLaunch",
    "RecognizedItem",
    "QuoteCreate",
    "QuoteOut",
    "RefreshReport",
    "TitleResolveRequest",
    "TitleResolveResponse",
]
