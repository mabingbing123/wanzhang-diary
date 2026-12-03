"""采集任务的结果模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CrawlResult(BaseModel):
    """一轮采集的统计结果。"""

    games: int = Field(description="参与采集的资产数")
    collected: int = Field(description="新增报价条数")
    blocked: int = Field(description="被验证码 / 登录墙拦截的站点数")
    errors: list[str] = Field(default_factory=list, description="错误明细（最多保留 20 条）")
    needs_login: list[str] = Field(
        default_factory=list, description="需要重新登录的平台（浏览器采集器专用）"
    )
    refused: list[str] = Field(
        default_factory=list, description="站点主动拒绝自动化的平台（只能手动录价）"
    )
    rate_limited: list[str] = Field(
        default_factory=list, description="被限流的平台（访问频繁，等几分钟再查就行）"
    )
    linked: int = Field(default=0, description="本轮里「有绑定链接的资产 × 平台」的查询次数")
    from_links: int = Field(default=0, description="其中真正从商品详情页取到价的条数")
