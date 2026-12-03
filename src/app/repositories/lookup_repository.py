"""``title_lookup`` 缓存表的数据访问。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import TitleLookup


@dataclass(slots=True)
class LookupRow:
    """一条缓存记录（脱离 ORM 生命周期，避免异步会话下的过期访问）。"""

    keyword: str
    best: str
    candidates: list[str]
    source: str
    updated_at: str


class LookupRepository:
    """名称补全结果的读写。"""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, keyword: str) -> LookupRow | None:
        """取一条缓存，没有返回 ``None``。"""
        row = await self._session.get(TitleLookup, keyword)
        if row is None:
            return None
        return LookupRow(
            keyword=row.keyword,
            best=row.best,
            candidates=_loads(row.candidates),
            source=row.source,
            updated_at=row.updated_at,
        )

    async def upsert(
        self,
        *,
        keyword: str,
        best: str,
        candidates: list[str],
        source: str,
    ) -> None:
        """写入 / 覆盖一条缓存（不提交，事务边界在 service）。"""
        payload = json.dumps(candidates, ensure_ascii=False)
        row = await self._session.get(TitleLookup, keyword)
        if row is None:
            self._session.add(
                TitleLookup(keyword=keyword, best=best, candidates=payload, source=source)
            )
        else:
            row.best = best
            row.candidates = payload
            row.source = source
            row.updated_at = _now()
        await self._session.flush()

    async def purge_older_than(self, days: int) -> int:
        """清掉 ``days`` 天前的缓存，返回删除条数。"""
        result = await self._session.execute(
            delete(TitleLookup).where(
                TitleLookup.updated_at < _cutoff(days),
            )
        )
        return result.rowcount or 0


def _loads(raw: str) -> list[str]:
    try:
        data = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    return [str(item) for item in data] if isinstance(data, list) else []


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cutoff(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
