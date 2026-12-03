"""采集触发路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ...dependencies import get_crawl_service
from ...schemas import CrawlResult
from ...services import CrawlService

router = APIRouter(tags=["crawl"])

CrawlServiceDep = Annotated[CrawlService, Depends(get_crawl_service)]


@router.post("/crawl", response_model=CrawlResult, summary="立即采集一轮")
async def trigger_crawl(service: CrawlServiceDep) -> CrawlResult:
    """手动触发一轮公开页面采集。

    未配置 ``SITE_REGISTRY`` 时为空操作，会在 ``errors`` 里说明原因。
    """
    return await service.crawl_watchlist()
