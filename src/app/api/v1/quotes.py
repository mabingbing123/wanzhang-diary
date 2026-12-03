"""报价录入路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel, Field

from ...dependencies import get_asset_service
from ...models import Quote
from ...schemas import QuoteCreate, QuoteOut
from ...services import AssetService

router = APIRouter(prefix="/games", tags=["quotes"])

AssetServiceDep = Annotated[AssetService, Depends(get_asset_service)]
GameIdPath = Annotated[int, Path(ge=1, description="资产 ID")]


class ConfirmResponse(BaseModel):
    """「价格没变」的响应。"""

    ok: bool = True
    refreshed: int = Field(description="刷新的商家数量，0 表示该资产还没有任何报价")


@router.post(
    "/{game_id}/quotes",
    response_model=QuoteOut,
    status_code=status.HTTP_201_CREATED,
    summary="录入回收价",
)
async def add_quote(game_id: GameIdPath, payload: QuoteCreate, service: AssetServiceDep) -> Quote:
    """给指定资产录入一条回收报价（追加，不覆盖历史）。"""
    return await service.add_quote(game_id, payload)


@router.post("/{game_id}/confirm", response_model=ConfirmResponse, summary="价格没变")
async def confirm_unchanged(game_id: GameIdPath, service: AssetServiceDep) -> ConfirmResponse:
    """「价格没变」：按原价重新记一遍，只刷新时间戳，不用重填数字。"""
    refreshed = await service.confirm_unchanged(game_id)
    return ConfirmResponse(refreshed=refreshed)
