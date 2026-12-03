"""商品链接的业务操作。

把「用户粘进来的一坨东西」变成「某平台的一条商品链接」，
并把校验失败翻译成人话（``ValidationError`` 的消息会直接显示在界面上）。
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ..collectors.links import normalize
from ..config import settings
from ..exceptions import NotFoundError, ValidationError
from ..models import GameLink
from ..repositories import GameLinkRepository, GameRepository
from ..schemas import GameLinkIn


class LinkService:
    """绑定 / 解绑 / 查询商品链接。"""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        links: GameLinkRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._links = links

    async def _ensure_game(self, game_id: int) -> None:
        if await self._games.get(game_id) is None:
            raise NotFoundError(f"资产不存在: id={game_id}")

    async def list_for_game(self, game_id: int) -> Sequence[GameLink]:
        """某件资产已绑的全部链接。"""
        await self._ensure_game(game_id)
        return await self._links.list_for_game(game_id)

    async def bind(self, game_id: int, data: GameLinkIn) -> GameLink:
        """绑定（或替换）某个平台的商品链接。

        Raises:
            ValidationError: 粘的不是链接、平台认不出、平台当前已关闭、
                或给的是搜索结果页。
        """
        await self._ensure_game(game_id)
        try:
            # 只接受当前启用的平台：关掉的平台绑了也采不到，不如当场说清楚
            platform, url = normalize(data.url, data.platform, allowed=settings.enabled_platforms)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        link = await self._links.upsert(game_id=game_id, platform=platform, url=url, title=None)
        await self._session.commit()
        return link

    async def unbind(self, game_id: int, platform: str) -> None:
        """解绑某个平台。"""
        await self._ensure_game(game_id)
        if not await self._links.delete(game_id, platform):
            raise NotFoundError(f"这件资产没有绑定「{platform}」的链接")
        await self._session.commit()
