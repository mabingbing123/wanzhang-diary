"""报价相关的请求 / 响应模型。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class QuoteCreate(BaseModel):
    """录入一条回收报价。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    merchant: str = Field(min_length=1, max_length=40, description="回收商名称")
    price: int = Field(gt=0, description="回收价，单位：分，必须大于 0")
    quote_date: str | None = Field(
        default=None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="报价日期，不传则取今天",
    )


class QuoteOut(BaseModel):
    """报价响应体。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    game_id: int
    merchant: str
    price: int
    source: str
    quote_date: str
    created_at: str
