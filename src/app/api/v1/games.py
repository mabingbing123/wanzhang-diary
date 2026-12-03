"""资产 CRUD 路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from ...dependencies import get_asset_service, get_link_service
from ...models import Game, GameLink
from ...schemas import GameCreate, GameLinkIn, GameLinkList, GameLinkOut, GameOut, GameUpdate
from ...services import AssetService, LinkService

router = APIRouter(prefix="/games", tags=["assets"])

AssetServiceDep = Annotated[AssetService, Depends(get_asset_service)]
LinkServiceDep = Annotated[LinkService, Depends(get_link_service)]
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


# ---------------- 商品链接 ----------------
# 为什么单独一组接口：四家平台的**搜索页**风控最狠（限流 / 登录墙 / 验证码），
# 而**商品详情页**宽松得多。绑一条链接，之后每次只查这一件，就不必再跟搜索页较劲。


@router.get("/{game_id}/links", response_model=GameLinkList, summary="已绑定的商品链接")
async def list_links(game_id: GameIdPath, service: LinkServiceDep) -> GameLinkList:
    """返回这件资产在各平台已绑定的链接。"""
    links = await service.list_for_game(game_id)
    return GameLinkList(game_id=game_id, links=[GameLinkOut.model_validate(link) for link in links])


@router.put("/{game_id}/links", response_model=GameLinkOut, summary="绑定商品链接")
async def bind_link(game_id: GameIdPath, payload: GameLinkIn, service: LinkServiceDep) -> GameLink:
    """绑定（或替换）某个平台的商品链接。

    平台留空会按域名自动识别；给的是搜索结果页会明确拒绝并提示复制商品页地址。
    同平台重复绑定就是覆盖，所以「重新粘一条」等于改绑。
    """
    return await service.bind(game_id, payload)


@router.delete(
    "/{game_id}/links/{platform}", status_code=status.HTTP_204_NO_CONTENT, summary="解绑"
)
async def unbind_link(game_id: GameIdPath, platform: str, service: LinkServiceDep) -> None:
    """解绑某个平台；没绑过返回 404。"""
    await service.unbind(game_id, platform)
