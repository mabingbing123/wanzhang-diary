"""资产（卡带 / 主机 / 数码设备）ORM 模型。

表结构与 v0.1 的 SQLite 手写建表语句保持一致，因此可以直接复用旧数据库文件。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base

if TYPE_CHECKING:
    from .link import GameLink
    from .quote import Quote


class Game(Base):
    """一件游戏资产。"""

    __tablename__ = "games"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str] = mapped_column(
        String(20), nullable=False, default="", server_default=text("''")
    )
    category: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="cartridge",
        server_default=text("'cartridge'"),
        comment="cartridge | console | device",
    )
    cost_price: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0"), comment="成本，单位：分"
    )
    purchase_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    watch: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
        comment="1=关注/考虑出手，0=仅收藏",
    )
    created_at: Mapped[str] = mapped_column(
        String(19),
        nullable=False,
        server_default=text("(datetime('now','localtime'))"),
    )

    # 报价集合默认不加载：异步会话下隐式懒加载会抛 MissingGreenlet，
    # 需要时请显式 selectinload，或直接查 QuoteRepository。
    quotes: Mapped[list["Quote"]] = relationship(
        back_populates="game", lazy="raise", passive_deletes=True
    )
    # 各平台的商品链接，理由同 quotes：异步会话下不允许隐式懒加载
    links: Mapped[list["GameLink"]] = relationship(
        back_populates="game", lazy="raise", passive_deletes=True
    )
