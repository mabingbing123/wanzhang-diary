"""看板（汇总视图）响应模型。

这些字段都是**计算得出**的，不落库，由 ``BoardService`` 组装。

价格有两套口径，别混：
- ``avg_price``：各平台均价的平均，用来「看行情整体大概多少」
- ``low_price``：各平台里**最低**的那个价，盈亏以它为准（保守估算「现在出手能拿回多少」）
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Freshness = Literal["fresh", "normal", "stale"]
"""fresh=≤3天，normal=4~14天，stale=>14天。"""


class QuoteCell(BaseModel):
    """表格里的一格报价（平台均价）。"""

    price: int = Field(description="该平台均价，单位：分（同平台多家店取平均）")
    quote_date: str = Field(description="报价日期")
    source: str = Field(description="来源：manual / csv / crawl")
    days: int = Field(description="距今天数")
    freshness: Freshness = Field(description="时效等级")


class BoardRow(BaseModel):
    """看板的一行 = 一件资产 + 各平台均价 + 均价 / 最低价 + 盈亏。"""

    id: int
    name: str
    platform: str
    category: str
    cost_price: int
    purchase_date: str | None = None
    note: str | None = None
    watch: int = 1

    quotes: dict[str, QuoteCell] = Field(default_factory=dict, description="平台 -> 均价")
    avg_price: int | None = Field(
        default=None, description="各平台均价的平均，单位：分；仅作行情参考"
    )
    low_merchant: str | None = Field(default=None, description="均价最低的平台")
    low_price: int | None = Field(default=None, description="最低平台均价，单位：分；盈亏以它为准")
    best_merchant: str | None = Field(default=None, description="均价最高的平台")
    best_price: int | None = Field(default=None, description="最高平台均价，单位：分")
    profit: int | None = Field(default=None, description="盈亏 = 最低价 - 成本，单位：分")
    profit_rate: float | None = Field(default=None, description="收益率，百分比")
    days: int = Field(default=999, description="各平台里最新一条报价的距今天数")
    freshness: Freshness = "stale"


class BoardSummary(BaseModel):
    """顶部四张汇总卡的数据。"""

    count: int = Field(description="资产数量")
    priced_count: int = Field(default=0, description="有平台报价的资产数（其余算不出盈亏）")
    total_cost: int = Field(description="总投入，单位：分")
    total_avg: int = Field(default=0, description="均价总值，单位：分（行情参考，不参与盈亏）")
    total_low: int = Field(default=0, description="最低价总值，单位：分（盈亏以它为准）")
    total_profit: int = Field(description="总盈亏，单位：分（只算有报价的资产）")
    total_profit_rate: float | None = Field(default=None, description="总收益率，百分比")
    stale_count: int = Field(description="超过 14 天未刷新的资产数")


class BoardData(BaseModel):
    """整个看板。"""

    rows: list[BoardRow]
    summary: BoardSummary
    merchants: list[str] = Field(
        description="表格的平台列（固定顺序，白名单见 GPT_BOARD_PLATFORMS）"
    )
    last_check: str = Field(default="", description="最近一次查价时间 HH:MM:SS，空=今天还没查")
