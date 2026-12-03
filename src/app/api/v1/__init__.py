"""v1 路由聚合。

统一挂到 ``/api/v1``（对外主入口），同时兼容挂在 ``/api``（v0.1 旧路径），
所以以前写好的脚本 / 快捷指令不用改就能继续用。
"""

from fastapi import APIRouter

from . import board, crawl, games, imports, quotes, system

router = APIRouter()
router.include_router(system.router)
router.include_router(games.router)
router.include_router(quotes.router)
router.include_router(board.router)
router.include_router(crawl.router)
router.include_router(imports.router)

__all__ = ["router"]
