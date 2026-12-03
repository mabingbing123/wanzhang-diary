"""资产相关的请求 / 响应模型。

金额字段一律为「分」（int），由前端负责展示成元。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["cartridge", "console", "device"]
"""cartridge=卡带，console=主机，device=其他数码设备。"""

_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


class GameCreate(BaseModel):
    """新增资产。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120, description="资产名称")
    platform: str = Field(default="", max_length=20, description="NS / NS2 / PS5 / PS4 ...")
    category: Category = Field(default="cartridge", description="资产类别")
    cost_price: int = Field(default=0, ge=0, description="买入成本，单位：分")
    purchase_date: str | None = Field(
        default=None, pattern=_DATE_PATTERN, description="购买日期 YYYY-MM-DD"
    )
    note: str | None = Field(default=None, max_length=500, description="备注")
    watch: int = Field(default=1, ge=0, le=1, description="1=关注，0=仅收藏")


class GameUpdate(BaseModel):
    """局部更新资产：只更新显式传入的字段。

    依赖 ``model_dump(exclude_unset=True)`` 区分「没传」与「显式传 None」，
    这样可以把 ``purchase_date`` 置空而不会误清空其他字段。
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=120)
    platform: str | None = Field(default=None, max_length=20)
    category: Category | None = None
    cost_price: int | None = Field(default=None, ge=0)
    purchase_date: str | None = Field(default=None, pattern=_DATE_PATTERN)
    note: str | None = Field(default=None, max_length=500)
    watch: int | None = Field(default=None, ge=0, le=1)


class GameOut(BaseModel):
    """资产响应体。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    platform: str
    category: str
    cost_price: int
    purchase_date: str | None
    note: str | None
    watch: int
    created_at: str
