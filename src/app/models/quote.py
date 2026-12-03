"""回收报价 ORM 模型。

同一 (game_id, merchant) 会有多条历史记录，取最新一条作为当前报价——
保留全量历史是为了后续做价格曲线，不必改表结构。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base

if TYPE_CHECKING:
    from .game import Game


class Quote(Base):
    """某个回收商对某件资产的一条报价。"""

    __tablename__ = "quotes"
    __table_args__ = (Index("idx_quotes_game", "game_id", "merchant", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), nullable=False)
    merchant: Mapped[str] = mapped_column(String(40), nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False, comment="报价，单位：分")
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="manual",
        server_default=text("'manual'"),
        comment="manual | csv | crawl",
    )
    quote_date: Mapped[str] = mapped_column(String(10), nullable=False, comment="YYYY-MM-DD")
    created_at: Mapped[str] = mapped_column(
        String(19),
        nullable=False,
        server_default=text("(datetime('now','localtime'))"),
    )

    game: Mapped["Game"] = relationship(back_populates="quotes", lazy="raise")
