"""看板数据路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ...dependencies import get_board_service
from ...schemas import BoardData
from ...services import BoardService

router = APIRouter(tags=["board"])

BoardServiceDep = Annotated[BoardService, Depends(get_board_service)]


@router.get("/board", response_model=BoardData, summary="看板数据")
async def get_board(service: BoardServiceDep) -> BoardData:
    """返回整张看板：每行的成本 / 各商家报价 / 最高价 / 盈亏 / 时效，以及汇总。"""
    return await service.build()
