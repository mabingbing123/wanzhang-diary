"""系统级路由：健康检查、预置回收商。"""

from __future__ import annotations

from fastapi import APIRouter

from ...config import settings

router = APIRouter(tags=["system"])


@router.get("/health", summary="健康检查")
async def health() -> dict[str, str]:
    """进程存活探针，供 Docker / 监控使用。"""
    return {"status": "ok", "app": settings.app_name, "version": settings.version}


@router.get("/merchants", response_model=list[str], summary="预置平台")
async def list_merchants() -> list[str]:
    """录价下拉框的选项：淘宝 / 京东 / 拼多多 / 闲鱼（看板也只展示这几个）。"""
    return settings.default_merchants
