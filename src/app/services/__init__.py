"""业务逻辑层（services）。

事务边界在这一层：一个 service 方法 = 一个原子操作，成功则 commit，异常则整体回滚。
API 层只负责解析请求、调用 service、翻译异常，不含业务判断。
"""

from .asset_service import AssetService
from .board_service import BoardService
from .browser_setup import launch_login_window
from .crawl_service import CrawlService
from .import_service import ImportService
from .link_service import LinkService
from .refresh_service import RefreshService, last_check_text
from .title_resolver import ResolveOutcome, TitleResolver

__all__ = [
    "AssetService",
    "BoardService",
    "CrawlService",
    "ImportService",
    "LinkService",
    "RefreshService",
    "ResolveOutcome",
    "TitleResolver",
    "last_check_text",
    "launch_login_window",
]
