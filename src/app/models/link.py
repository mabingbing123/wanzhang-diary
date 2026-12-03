"""商品链接 ORM 模型。

为什么需要这张表：四家平台的**搜索页**是风控最狠的地方（京东「访问频繁」、
淘宝「亲，请登录」、拼多多「系统繁忙」），而**商品详情页**风控弱得多。
所以让用户搜一次、挑中那件商品、把链接存下来，之后每次只查这一条链接。

一件资产在每个平台最多绑一条链接（同一件东西你不会在淘宝买两家），
所以 ``(game_id, platform)`` 做唯一约束，重复绑定就是覆盖。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base

if TYPE_CHECKING:
    from .game import Game


class GameLink(Base):
    """某件资产在某个平台上的商品链接。"""

    __tablename__ = "game_links"
    __table_args__ = (UniqueConstraint("game_id", "platform", name="uq_game_links_game_platform"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="淘宝 | 京东 | 拼多多 | 闲鱼"
    )
    url: Mapped[str] = mapped_column(String(600), nullable=False, comment="商品详情页地址")
    title: Mapped[str | None] = mapped_column(
        String(240), nullable=True, comment="绑定时页面上的标题，便于人工核对"
    )
    created_at: Mapped[str] = mapped_column(
        String(19),
        nullable=False,
        server_default=text("(datetime('now','localtime'))"),
    )

    game: Mapped["Game"] = relationship(back_populates="links", lazy="raise")
