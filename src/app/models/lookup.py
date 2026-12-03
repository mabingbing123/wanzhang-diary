"""联网补全名称的查询缓存表。

同一个「截断名」在一次导入里会被反复查（用户点重查、重复导入同一张图），
而公开资料库大多建议低频访问。把结果落库缓存一个月，
既省请求，也让断网时的体验不至于一下子退化。
"""

from __future__ import annotations

from sqlalchemy import String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base


class TitleLookup(Base):
    """一个查询关键词的补全结果。"""

    __tablename__ = "title_lookup"

    keyword: Mapped[str] = mapped_column(
        String(120), primary_key=True, comment="清洗后的查询词（已归一化）"
    )
    best: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=text("''"), comment="最像的完整名"
    )
    candidates: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]", server_default=text("'[]'"), comment="候选名 JSON 数组"
    )
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="", server_default=text("''"), comment="命中的数据源"
    )
    updated_at: Mapped[str] = mapped_column(
        String(19),
        nullable=False,
        server_default=text("(datetime('now','localtime'))"),
        comment="本地时间字符串，用于判断缓存是否过期",
    )
