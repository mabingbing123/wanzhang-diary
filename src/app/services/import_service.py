"""图片导入：截图 → 识别 → 名称补全 → 人工确认 → 落库。

职责边界：
- 识别（CPU 密集）放到线程池，避免卡住事件循环；
- 名称补全并发有上限（``lookup_concurrency``），失败只降级不报错；
- 规则过滤只给「建议」，最终由用户在确认表格里决定；
- 落库走一个事务，失败整体回滚，不会留下半截账。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..exceptions import ServiceUnavailableError, ValidationError
from ..recognizers import PLATFORM_LABELS, OcrError, OcrResult, get_engine, parse_items
from ..repositories import GameRepository, LookupRepository
from ..schemas import (
    CATEGORY_LABELS,
    GameCreate,
    ImportAnalysis,
    ImportConfirmResult,
    RecognizedItem,
    TitleResolveResponse,
)
from .title_resolver import ResolveOutcome, TitleResolver

logger = logging.getLogger(__name__)


def _key(name: str) -> str:
    """用于判断「是不是同一件东西」的名称归一化。"""
    return "".join(name.split()).lower()


def _looks_existing(key: str, existing: set[str]) -> bool:
    """判断识别出的名称是否像库里已有资产。

    截图里的标题往往带一堆后缀（"红色沙漠 港版首发 Day One Edit"），
    跟库里手写的"红色沙漠"做全等比对会漏判，所以用包含关系兜一层。

    只认「库里的名字是识别名的前缀/子串」这一种方向：识别得更长，说明
    多半是同一件东西带了后缀。反过来（识别名比库里短）不认——名称规范
    化之后「塞尔达传说 王国之泪」会被识别成系列名「塞尔达传说」，那是
    另一作，不是重复；误判成重复会让人以为记过账，结果漏记。
    """
    if key in existing:
        return True
    if len(key) < 3:
        return False
    return any(len(item) >= 3 and item in key for item in existing)


def _recognize(image: bytes) -> tuple[OcrResult, list]:
    """同步执行 OCR + 解析（在线程池里跑）。"""
    result = get_engine().read(image)
    return result, parse_items(result)


class ImportService:
    """从截图里批量建资产。"""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        lookups: LookupRepository | None = None,
    ) -> None:
        self._session = session
        self._games = games
        self._lookups = lookups or LookupRepository(session)

    # ---------------- 识别 ----------------
    async def analyze(self, image: bytes, *, online: bool = True) -> ImportAnalysis:
        """识别截图，返回候选资产（不入库）。

        Args:
            image: 原始图片字节。
            online: 是否允许联网补全被截断的游戏名。
        """
        if not image:
            raise ValidationError("图片内容为空")

        try:
            result, parsed = await asyncio.to_thread(_recognize, image)
        except OcrError as exc:
            # 引擎不可用属于环境问题，翻译成 503 让前端给出可操作提示
            raise ServiceUnavailableError(str(exc)) from exc

        outcomes = await self._resolve_all(parsed, online=online)

        existing = {_key(game.name) for game in await self._games.list_all()}
        seen: set[str] = set()
        items: list[RecognizedItem] = []

        for index, item in enumerate(parsed):
            outcome = outcomes.get(index)
            name = outcome.name if outcome and outcome.name else item.name

            key = _key(name)
            duplicate = _looks_existing(key, existing) or key in seen
            seen.add(key)

            keep = item.keep and not duplicate
            reason = item.reason
            if duplicate and reason is None:
                reason = "库里已经有同名资产，默认跳过"

            items.append(
                RecognizedItem(
                    name=name,
                    name_raw=item.name,
                    platform=item.platform,
                    platform_label=PLATFORM_LABELS.get(item.platform, ""),
                    category=item.category,  # type: ignore[arg-type]
                    category_label=CATEGORY_LABELS.get(item.category, ""),
                    cost_price=item.cost_price,
                    keep=keep,
                    reason=reason,
                    confidence=item.confidence,
                    raw_title=item.raw_title,
                    duplicate=duplicate,
                    truncated=item.truncated,
                    candidates=outcome.candidates if outcome else [],
                    source=outcome.source if outcome else "",
                    source_label=outcome.source_label if outcome else "",
                    note=(outcome.note if outcome else "")
                    or ("已按本地别名表补全" if item.alias_filled else ""),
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
            lookup_online=online and settings.lookup_enabled,
            lookup_filled=sum(1 for item in items if item.name != item.name_raw),
            lookup_candidates=sum(len(item.candidates) for item in items),
        )

    async def _resolve_all(self, parsed: Sequence, *, online: bool) -> dict[int, ResolveOutcome]:
        """并发补全所有名字，返回 ``{下标: 结果}``。

        任何一条失败都只影响它自己——补全只是锦上添花，
        不能让「查不到资料」变成「导入失败」。
        """
        if not online or not settings.lookup_enabled or not parsed:
            return {}

        resolver = TitleResolver(self._lookups, timeout=settings.lookup_timeout)
        semaphore = asyncio.Semaphore(settings.lookup_concurrency)

        async def one(index: int, item) -> tuple[int, ResolveOutcome]:
            async with semaphore:
                outcome = await resolver.resolve(item.name, truncated=item.truncated)
                return index, outcome

        try:
            results = await asyncio.gather(
                *(one(i, item) for i, item in enumerate(parsed)),
                return_exceptions=True,
            )
        finally:
            await resolver.aclose()

        outcomes: dict[int, ResolveOutcome] = {}
        for index, result in enumerate(results):
            if isinstance(result, BaseException):
                logger.info("名称补全跳过（第 %d 条）：%s", index, result)
                continue
            item_index, outcome = result
            outcomes[item_index] = outcome

        if outcomes:
            # 缓存写入要落盘，否则下次同样的截图还得重新查
            await self._session.commit()
        return outcomes

    async def resolve_one(
        self,
        name: str,
        *,
        platform: str = "",
        force: bool = True,
    ) -> TitleResolveResponse:
        """单条名称补全（前端点「重新查」时用）。"""
        resolver = TitleResolver(self._lookups, timeout=settings.lookup_timeout)
        try:
            outcome = await resolver.resolve(name, force=force)
        finally:
            await resolver.aclose()

        if settings.lookup_enabled:
            await self._session.commit()

        return TitleResolveResponse(
            name=outcome.name,
            candidates=outcome.candidates,
            source=outcome.source,
            source_label=outcome.source_label,
            filled=outcome.filled,
            note=outcome.note,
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
        if any(item.truncated for item in items):
            warnings.append("部分标题被截图截断，名称已尽量补全，导入前请核对一遍")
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
