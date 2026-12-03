"""采集器抽象基类。

设计原则：
- 采集器只负责「拿到报价」，不写库（写库交给 service，职责单一）。
- 单价统一用「分」返回，避免各采集器口径不一。
- 任何采集器都必须遵守低频、公开可见信息、遇阻断即停的原则。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass
class CollectedQuote:
    """单条采集结果。"""

    merchant: str
    price: int  # 单位：分
    source: str = "crawl"


class BaseCollector(ABC):
    """所有采集器的基类。"""

    name: str = "base"

    @abstractmethod
    async def collect(
        self, keyword: str, links: Mapping[str, str] | None = None
    ) -> list[CollectedQuote]:
        """采集一件东西在各平台的报价。

        Args:
            keyword: 搜索关键词（通常是游戏名）；没有链接时才用得上。
            links: ``{平台: 商品详情页 URL}``。给了链接就**只查这条链接**——
                搜索页是风控最狠的地方（限流、登录墙、验证码），
                商品详情页宽松得多，这也是唯一稳定的取价入口。

        Returns:
            CollectedQuote 列表；无结果返回空列表。

        Raises:
            CollectorBlocked: 遇到验证码/登录墙等阻断，应立即停止。
        """
        raise NotImplementedError

    async def aclose(self) -> None:
        """释放资源（如浏览器进程）。默认无资源可释放，需要时覆盖。"""
        return None


class CollectorBlocked(RuntimeError):
    """采集被目标站点阻断（验证码 / 登录墙 / 频率限制）。

    捕获后应停止采集并提示用户改用手动录入，绝不尝试绕过。
    """
