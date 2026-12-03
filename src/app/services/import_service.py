"""图片导入：截图 → 识别 → 人工确认 → 落库。

职责边界：
- 识别（CPU 密集）放到线程池，避免卡住事件循环；
- 规则过滤只给「建议」，最终由用户在确认表格里决定；
- 落库走一个事务，失败整体回滚，不会留下半截账。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ..exceptions import ServiceUnavailableError, ValidationError
from ..recognizers import OcrError, OcrResult, get_engine, parse_items
from ..repositories import GameRepository
from ..schemas import (
    GameCreate,
    ImportAnalysis,
    ImportConfirmResult,
    RecognizedItem,
)

logger = logging.getLogger(__name__)


def _key(name: str) -> str:
    """用于判断「是不是同一件东西」的名称归一化。"""
    return "".join(name.split()).lower()


def _looks_existing(key: str, existing: set[str]) -> bool:
    """判断识别出的名称是否像库里已有资产。

    截图里的标题往往带一堆后缀（"红色沙漠 港版首发 Day One Edit"），
    跟库里手写的"红色沙漠"做全等比对会漏判，所以用包含关系兜一层。
    宁可多提示一句「可能重复」，也不要悄悄建两条一样的账。
    """
    if key in existing:
        return True
    if len(key) < 3:
        return False
    return any(len(item) >= 3 and (item in key or key in item) for item in existing)


def _recognize(image: bytes) -> tuple[OcrResult, list]:
    """同步执行 OCR + 解析（在线程池里跑）。"""
    result = get_engine().read(image)
    return result, parse_items(result)


class ImportService:
    """从截图里批量建资产。"""

    def __init__(self, session: AsyncSession, games: GameRepository) -> None:
        self._session = session
        self._games = games

    # ---------------- 识别 ----------------
    async def analyze(self, image: bytes) -> ImportAnalysis:
        """识别截图，返回候选资产（不入库）。"""
        if not image:
            raise ValidationError("图片内容为空")

        try:
            result, parsed = await asyncio.to_thread(_recognize, image)
        except OcrError as exc:
            # 引擎不可用属于环境问题，翻译成 503 让前端给出可操作提示
            raise ServiceUnavailableError(str(exc)) from exc

        existing = {_key(game.name) for game in await self._games.list_all()}
        seen: set[str] = set()
        items: list[RecognizedItem] = []

        for item in parsed:
            key = _key(item.name)
            duplicate = _looks_existing(key, existing) or key in seen
            seen.add(key)

            keep = item.keep and not duplicate
            reason = item.reason
            if duplicate and reason is None:
                reason = "库里已经有同名资产，默认跳过"

            items.append(
                RecognizedItem(
                    name=item.name,
                    platform=item.platform,
                    category=item.category,  # type: ignore[arg-type]
                    cost_price=item.cost_price,
                    keep=keep,
                    reason=reason,
                    confidence=item.confidence,
                    raw_title=item.raw_title,
                    duplicate=duplicate,
                )
            )

        kept = sum(1 for item in items if item.keep)
        return ImportAnalysis(
            items=items,
            total_lines=len(result.lines),
            price_count=len(items),
            kept_count=kept,
            excluded_count=len(items) - kept,
            engine=result.engine,
            warnings=self._warnings(result, items),
        )

    @staticmethod
    def _warnings(result: OcrResult, items: Sequence[RecognizedItem]) -> list[str]:
        """给出「为什么没识别到」的可操作提示，而不是干瞪眼。"""
        warnings: list[str] = []
        if not result.lines:
            warnings.append("这张图里没认出任何文字，换一张更清晰的截图试试")
        elif not items:
            warnings.append(
                "认出了文字，但没找到价格（¥ 金额）。"
                "请确认截图里包含商品价格，或补一张价格部分的截图"
            )
        elif not any(item.keep for item in items):
            warnings.append("识别到的都不是游戏或主机（可能是配件/虚拟商品），如有需要请手动勾选")
        if items and all(item.cost_price == 0 for item in items):
            warnings.append("价格都没识别出来，请在表格里手动补一下")
        return warnings

    # ---------------- 落库 ----------------
    async def confirm(self, items: Sequence[GameCreate]) -> ImportConfirmResult:
        """把用户确认过的行一次性写入（重名跳过，其余原子提交）。"""
        if not items:
            raise ValidationError("没有勾选任何要导入的资产")

        existing: set[str] = {_key(game.name) for game in await self._games.list_all()}
        created = 0
        skipped = 0
        errors: list[str] = []

        for data in items:
            key = _key(data.name)
            if key in existing:
                skipped += 1
                errors.append(f"{data.name}：已存在同名资产，已跳过")
                continue
            await self._games.create(**data.model_dump())
            existing.add(key)
            created += 1

        if created:
            await self._session.commit()
        logger.info("图片导入：新增 %d 条，跳过 %d 条", created, skipped)
        return ImportConfirmResult(created=created, skipped=skipped, errors=errors)
