"""应用入口：FastAPI + 定时采集 + 看板页面。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import repositories as repo
from .config import APP_NAME, DAILY_HOUR, DAILY_MINUTE, DEFAULT_MERCHANTS
from .db import init_db
from .services.crawl_service import crawl_watchlist
from .services.price_service import build_board

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("gpt")

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
scheduler = BackgroundScheduler()


# ---------------- 请求体模型 ----------------
class GameIn(BaseModel):
    name: str = Field(min_length=1)
    platform: str = ""
    category: str = "cartridge"
    cost_price: int = Field(default=0, ge=0)  # 分
    purchase_date: str | None = None
    note: str | None = None
    watch: int = 1


class GamePatch(BaseModel):
    name: str | None = None
    platform: str | None = None
    category: str | None = None
    cost_price: int | None = Field(default=None, ge=0)
    purchase_date: str | None = None
    note: str | None = None
    watch: int | None = None


class QuoteIn(BaseModel):
    merchant: str = Field(min_length=1)
    price: int = Field(gt=0)  # 分


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # 每日定时采集
    scheduler.add_job(
        crawl_watchlist,
        CronTrigger(hour=DAILY_HOUR, minute=DAILY_MINUTE),
        id="daily_crawl",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("定时采集已启动：每天 %02d:%02d", DAILY_HOUR, DAILY_MINUTE)
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title=APP_NAME, lifespan=lifespan)


# ---------------- 页面 ----------------
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    board = build_board()
    return TEMPLATES.TemplateResponse(
        request=request,
        name="index.html",
        context={"board": board, "merchants": DEFAULT_MERCHANTS,
                 "app_name": APP_NAME},
    )


# ---------------- API ----------------
@app.get("/api/board")
async def api_board():
    return build_board()


@app.get("/api/merchants")
async def api_merchants():
    return DEFAULT_MERCHANTS


@app.post("/api/games")
async def api_create_game(payload: GameIn):
    gid = repo.create_game(
        name=payload.name,
        platform=payload.platform,
        category=payload.category,
        cost_price=payload.cost_price,
        purchase_date=payload.purchase_date,
        note=payload.note,
        watch=payload.watch,
    )
    return {"id": gid}


@app.put("/api/games/{game_id}")
async def api_update_game(game_id: int, payload: GamePatch):
    if repo.get_game(game_id) is None:
        raise HTTPException(404, "资产不存在")
    repo.update_game(game_id, payload.model_dump(exclude_unset=True))
    return {"ok": True}


@app.delete("/api/games/{game_id}")
async def api_delete_game(game_id: int):
    if repo.get_game(game_id) is None:
        raise HTTPException(404, "资产不存在")
    repo.delete_game(game_id)
    return {"ok": True}


@app.post("/api/games/{game_id}/quotes")
async def api_add_quote(game_id: int, payload: QuoteIn):
    if repo.get_game(game_id) is None:
        raise HTTPException(404, "资产不存在")
    qid = repo.add_quote(
        game_id=game_id, merchant=payload.merchant,
        price=payload.price, source="manual",
    )
    return {"id": qid}


@app.post("/api/games/{game_id}/confirm")
async def api_confirm(game_id: int):
    """「价格没变」：用最新价重录一条，刷新时效，不用重填数字。"""
    if repo.get_game(game_id) is None:
        raise HTTPException(404, "资产不存在")
    latest = repo.latest_quotes_all().get(game_id, {})
    for merchant, q in latest.items():
        repo.add_quote(game_id=game_id, merchant=merchant,
                       price=q["price"], source="manual")
    return {"ok": True, "refreshed": len(latest)}


@app.post("/api/crawl")
def api_crawl():
    """手动触发一轮采集（公开页面；未配置站点时为空操作）。

    用同步 def：FastAPI 会放到线程池执行，避免阻塞事件循环，
    也避免 asyncio.run 在已有事件循环中报错。
    """
    return crawl_watchlist()


if __name__ == "__main__":
    import uvicorn

    from .config import HOST, PORT

    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False)
