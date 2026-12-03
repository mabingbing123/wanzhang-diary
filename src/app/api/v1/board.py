"""看板数据路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ...dependencies import get_board_service, get_refresh_service
from ...schemas import BoardData, LoginLaunch, RefreshReport
from ...services import BoardService, RefreshService, launch_login_window

router = APIRouter(tags=["board"])

BoardServiceDep = Annotated[BoardService, Depends(get_board_service)]
RefreshServiceDep = Annotated[RefreshService, Depends(get_refresh_service)]


@router.get("/board", response_model=BoardData, summary="看板数据")
async def get_board(service: BoardServiceDep) -> BoardData:
    """返回整张看板：每行的成本 / 各平台均价 / 均价 / 最低价 / 盈亏 / 时效，以及汇总。"""
    return await service.build()


@router.post("/board/refresh", response_model=RefreshReport, summary="查一轮四平台行情")
async def refresh_board(
    service: RefreshServiceDep,
    force: Annotated[bool, Query(description="忽略冷却，手动点「立即查价」时用")] = False,
) -> RefreshReport:
    """跑一轮行情查询（页面每次打开都会自动打这个接口）。

    无论跑没跑都会返回一份报告：``ran=false`` 时 ``skipped`` 说明原因
    （``busy`` 上一轮没跑完 / ``cooling`` 冷却中 / ``disabled`` 配置关掉了）。
    """
    return await service.refresh(force=force)


@router.post("/board/browser-login", response_model=LoginLaunch, summary="弹出登录采集窗口")
async def browser_login() -> LoginLaunch:
    """在本机拉起一个浏览器窗口，让用户扫码登录淘宝 / 京东 / 拼多多 / 闲鱼。

    登录态写进 ``data/browser-profile``，之后「打开即查」直接复用。
    这是本机 GUI 操作：只开窗口，不代填账号、不碰密码、不绕过验证码。
    """
    started, message = launch_login_window()
    return LoginLaunch(started=started, message=message)
