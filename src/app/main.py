"""应用入口：组装路由、生命周期、定时任务与异常处理。

运行方式::

    uvicorn app.main:app --reload      # 开发
    python -m app.main                 # 直接跑（读取 GPT_HOST / GPT_PORT）
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api.v1 import router as v1_router
from .config import settings
from .db.session import dispose_engine, get_sessionmaker, init_db
from .exceptions import DomainError, NotFoundError, ServiceUnavailableError, ValidationError
from .repositories import GameRepository, QuoteRepository
from .services import CrawlService
from .web.pages import router as web_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("wanzhang")


async def run_scheduled_crawl() -> None:
    """定时任务入口：自己开一个会话（不在请求上下文里）。"""
    async with get_sessionmaker()() as session:
        service = CrawlService(session, GameRepository(session), QuoteRepository(session))
        result = await service.crawl_watchlist()
        logger.info("定时采集结果: %s", result.model_dump())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """启动：建表 + 起定时任务；关闭：停调度 + 释放连接池。"""
    await init_db()
    logger.info("数据库就绪: %s", settings.db_path)

    scheduler: AsyncIOScheduler | None = None
    if settings.enable_scheduler:
        scheduler = AsyncIOScheduler()
        scheduler.add_job(
            run_scheduled_crawl,
            CronTrigger(hour=settings.daily_hour, minute=settings.daily_minute),
            id="daily_crawl",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("定时采集已启动：每天 %02d:%02d", settings.daily_hour, settings.daily_minute)

    yield

    if scheduler is not None:
        scheduler.shutdown(wait=False)
    await dispose_engine()
    logger.info("应用已关闭")


def _register_exception_handlers(app: FastAPI) -> None:
    """把领域异常翻译成 HTTP 状态码，保持 service 层不依赖 FastAPI。"""

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": exc.message})

    @app.exception_handler(ValidationError)
    async def _invalid(_: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": exc.message})

    @app.exception_handler(ServiceUnavailableError)
    async def _unavailable(_: Request, exc: ServiceUnavailableError) -> JSONResponse:
        # OCR 引擎没装好这类问题：告诉用户「怎么修」，而不是只回一个 500
        return JSONResponse(status_code=503, content={"detail": exc.message})

    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": exc.message})


def create_app() -> FastAPI:
    """应用工厂（测试里可重复创建多个实例）。"""
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "记录游戏卡带 / 主机的买入成本，横向对比各平台回收价，自动算盈亏。"
            "金额字段单位统一为「分」。"
        ),
        lifespan=lifespan,
    )
    _register_exception_handlers(app)

    app.include_router(web_router)
    app.include_router(v1_router, prefix="/api/v1")
    # 兼容 v0.1 的旧路径（/api/games 等），不进 OpenAPI 文档避免重复
    app.include_router(v1_router, prefix="/api", include_in_schema=False)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)
