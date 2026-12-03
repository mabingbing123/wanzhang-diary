"""资产 CRUD 路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from ...dependencies import get_asset_service
from ...models import Game
from ...schemas import GameCreate, GameOut, GameUpdate
from ...services import AssetService

router = APIRouter(prefix="/games", tags=["assets"])

AssetServiceDep = Annotated[AssetService, Depends(get_asset_service)]
GameIdPath = Annotated[int, Path(ge=1, description="资产 ID")]


@router.get("", response_model=list[GameOut], summary="资产列表")
async def list_games(service: AssetServiceDep) -> list[Game]:
    """返回全部资产，按创建时间倒序。金额单位为分。"""
    return list(await service.list_assets())


@router.post(
    "",
    response_model=GameOut,
    status_code=status.HTTP_201_CREATED,
    summary="新增资产",
)
async def create_game(payload: GameCreate, service: AssetServiceDep) -> Game:
    """新增一件卡带 / 主机 / 数码设备。"""
    return await service.create(payload)


@router.get("/{game_id}", response_model=GameOut, summary="资产详情")
async def get_game(game_id: GameIdPath, service: AssetServiceDep) -> Game:
    """按 ID 查资产；不存在返回 404。"""
    return await service.get_asset(game_id)


# PATCH 是语义正确的方法；PUT 保留仅为兼容旧调用方
@router.patch("/{game_id}", response_model=GameOut, summary="更新资产（局部）")
@router.put("/{game_id}", response_model=GameOut, include_in_schema=False)
async def update_game(game_id: GameIdPath, payload: GameUpdate, service: AssetServiceDep) -> Game:
    """局部更新：只改显式传入的字段，未传字段保持原值。"""
    return await service.update(game_id, payload)


@router.delete("/{game_id}", status_code=status.HTTP_204_NO_CONTENT, summary="删除资产")
async def delete_game(game_id: GameIdPath, service: AssetServiceDep) -> None:
    """删除资产及其全部报价记录。"""
    await service.delete(game_id)
