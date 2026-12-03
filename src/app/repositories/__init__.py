"""数据访问层（repositories）。

职责边界：**只做数据存取**，不含业务规则、不提交事务（事务边界在 service）。
这样 service 可以把多次仓储调用组合成一个原子操作。
"""

from .game_repository import GameRepository
from .link_repository import GameLinkRepository
from .lookup_repository import LookupRepository, LookupRow
from .quote_repository import QuoteRepository

__all__ = [
    "GameLinkRepository",
    "GameRepository",
    "LookupRepository",
    "LookupRow",
    "QuoteRepository",
]
