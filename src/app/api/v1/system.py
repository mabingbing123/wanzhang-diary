"""系统级路由：健康检查、预置回收商。"""

from __future__ import annotations

from fastapi import APIRouter

from ...config import settings

router = APIRouter(tags=["system"])


@router.get("/health", summary="健康检查")
async def health() -> dict[str, str]:
    """进程存活探针，供 Docker / 监控使用。"""
    return {"status": "ok", "app": settings.app_name, "version": settings.version}


@router.get("/merchants", response_model=list[str], summary="预置回收商")
async def list_merchants() -> list[str]:
    """前端下拉框的默认选项（不限制实际可录入的商家）。"""
    return settings.default_merchants
