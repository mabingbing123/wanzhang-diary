"""商品链接的请求 / 响应模型。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class GameLinkIn(BaseModel):
    """绑定一条商品链接。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    url: str = Field(
        min_length=8,
        max_length=600,
        description="商品详情页地址；手机「分享 → 复制链接」带一堆说明文字也可以直接粘",
    )
    platform: str | None = Field(
        default=None,
        max_length=20,
        description="留空按域名自动识别（淘宝 / 京东 / 拼多多 / 闲鱼）",
    )


class GameLinkOut(BaseModel):
    """一条已绑定的链接。"""

    model_config = ConfigDict(from_attributes=True)

    platform: str
    url: str
    title: str | None
    created_at: str


class GameLinkList(BaseModel):
    """某件资产的全部链接。"""

    game_id: int
    links: list[GameLinkOut] = Field(default_factory=list)
