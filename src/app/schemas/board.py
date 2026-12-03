"""看板（汇总视图）响应模型。

这些字段都是**计算得出**的，不落库，由 ``BoardService`` 组装。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Freshness = Literal["fresh", "normal", "stale"]
"""fresh=≤3天，normal=4~14天，stale=>14天。"""


class QuoteCell(BaseModel):
    """表格里的一格报价。"""

    price: int = Field(description="报价，单位：分")
    quote_date: str = Field(description="报价日期")
    source: str = Field(description="来源：manual / csv / crawl")
    days: int = Field(description="距今天数")
    freshness: Freshness = Field(description="时效等级")


class BoardRow(BaseModel):
    """看板的一行 = 一件资产 + 各家报价 + 盈亏。"""

    id: int
    name: str
    platform: str
    category: str
    cost_price: int
    purchase_date: str | None = None
    note: str | None = None
    watch: int = 1

    quotes: dict[str, QuoteCell] = Field(default_factory=dict, description="商家 -> 最新报价")
    best_merchant: str | None = Field(default=None, description="报价最高的商家")
    best_price: int | None = Field(default=None, description="最高回收价，单位：分")
    profit: int | None = Field(default=None, description="盈亏，单位：分")
    profit_rate: float | None = Field(default=None, description="收益率，百分比")
    days: int = Field(default=999, description="最高价那条报价的距今天数")
    freshness: Freshness = "stale"


class BoardSummary(BaseModel):
    """顶部四张汇总卡的数据。"""

    count: int = Field(description="资产数量")
    total_cost: int = Field(description="总投入，单位：分")
    total_best: int = Field(description="最高回收总值，单位：分")
    total_profit: int = Field(description="总盈亏，单位：分")
    total_profit_rate: float | None = Field(default=None, description="总收益率，百分比")
    stale_count: int = Field(description="超过 14 天未刷新的资产数")


class BoardData(BaseModel):
    """整个看板。"""

    rows: list[BoardRow]
    summary: BoardSummary
    merchants: list[str] = Field(description="表格的动态列（出现过的回收商，按预置顺序排序）")
