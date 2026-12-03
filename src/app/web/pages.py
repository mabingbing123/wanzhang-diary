"""看板页面路由（Jinja2 服务端渲染）。

页面与 JSON API 共用同一个 service，保证「页面上看到的」和「接口返回的」
永远是同一套计算结果，不会出现两份逻辑各自漂移。
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from ..config import settings
from ..dependencies import get_board_service
from ..services import BoardService

router = APIRouter(tags=["pages"], include_in_schema=False)

_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATE_DIR))

BoardServiceDep = Annotated[BoardService, Depends(get_board_service)]


@router.get("/", response_class=HTMLResponse, summary="看板页面")
async def index(request: Request, service: BoardServiceDep) -> HTMLResponse:
    """渲染回收价看板。"""
    board = await service.build()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "board": board,
            "merchants": settings.default_merchants,
            "app_name": settings.app_name,
            # 打开页面是否自动查一轮行情（前端那支 JS 用）
            "auto_refresh": settings.refresh_on_open,
        },
    )
