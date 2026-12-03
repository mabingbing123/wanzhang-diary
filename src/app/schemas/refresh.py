"""打开页面时那一轮「查价」的结果回报。

前端每次打开页面都会调一次 ``POST /api/v1/board/refresh``，
无论查到没查到，都要能明确告诉用户「这轮到底跑了没有、为什么没跑、查到几条」。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SkipReason = Literal["busy", "cooling", "disabled"]
"""busy=上一轮还没跑完；cooling=冷却中；disabled=配置里关掉了自动查价。"""


class RefreshReport(BaseModel):
    """一轮查价的执行报告。"""

    ran: bool = Field(description="这一轮有没有真的去查")
    skipped: SkipReason | None = Field(default=None, description="没跑的原因")
    has_sources: bool = Field(
        default=False,
        description="是否配置了可用的查价源；False 时只能沿用上次录入的价格",
    )
    games: int = Field(default=0, description="参与的资产数（watch=1 且有报价需求的）")
    collected: int = Field(default=0, description="本轮取到并入库的报价条数")
    blocked: int = Field(default=0, description="被验证码 / 登录墙拦下的站点数")
    errors: list[str] = Field(default_factory=list, description="错误明细（最多 20 条）")
    needs_login: list[str] = Field(
        default_factory=list, description="登录态缺失 / 过期的平台，需点「登录采集」补一次"
    )
    refused: list[str] = Field(
        default_factory=list, description="站点主动拒绝自动化的平台，登录也没用，只能手动录价"
    )
    rate_limited: list[str] = Field(
        default_factory=list, description="被限流的平台（访问频繁），过几分钟再查即可"
    )
    linked: int = Field(default=0, description="本轮参与查询的「已绑定商品链接」条数")
    from_links: int = Field(default=0, description="其中真正从商品详情页取到价的条数")
    seconds: float = Field(default=0.0, description="本轮耗时（秒）")
    wait_seconds: int = Field(default=0, description="冷却中还差几秒可以再查")
    checked_at: str = Field(default="", description="本轮检查时间 HH:MM:SS")
    message: str = Field(default="", description="给用户看的一句话结论")
