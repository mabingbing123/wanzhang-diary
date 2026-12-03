"""把被截断的游戏名，联网补成完整名字。

**它解决什么**

二手平台把标题截成「任天堂Switch游戏卡带NS 塞尔...」，剥完噪声只剩「塞尔」，
用户根本记不清买的是哪一作。本模块拿这个名字去公开资料库查一遍，
挑最像的完整名，并把其它相近条目一起返回——**最终由用户点选**，不硬猜。

**数据源**（全部是公开、免登录、免 Key 的只读接口）

===========  =========================================================
萌娘百科      MediaWiki opensearch，中文 ACG 向，主机游戏覆盖最好
Steam         storesearch，多平台作品能补官方中文名
VNDB          galgame / 视觉小说专门库（「月姬」这类只有它查得到）
===========  =========================================================

**刻意不做的事**：不登录任何账号、不碰闲鱼/淘宝、不绕验证码、不高频轰炸。
一个名字最多 3 个请求、每个 3.5 秒超时；查不到就静默返回原名，
绝不让「补全失败」演变成「导入失败」。
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx

from ..recognizers.title_cleaner import looks_like_list_entry
from ..repositories import LookupRepository
from ..utils.time_utils import days_since

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- 数据源

_SOURCE_LABELS: dict[str, str] = {
    "moegirl": "萌娘百科",
    "steam": "Steam",
    "vndb": "VNDB",
    "cache": "本地缓存",
}

_MOEGIRL_API = "https://zh.moegirl.org.cn/api.php"
_STEAM_API = "https://store.steampowered.com/api/storesearch/"
_VNDB_API = "https://api.vndb.org/kana/vn"

_USER_AGENT = (
    "wanzhang-diary/0.4 (personal local use; +https://github.com/mabingbing123/wanzhang-diary)"
)

# 采纳联网结果的分数线：低于这个值宁可不改，也不要给用户一个错的名字
_ACCEPT_SCORE = 0.72
# 候选列表的最低分
_LIST_SCORE = 0.45
# 一次最多返回几个候选
_MAX_CANDIDATES = 5
# 缓存有效期（天）
_CACHE_DAYS = 30

# 尾部括号注释（"塞尔达传说 旷野之息（游戏）"），条目的消歧义后缀不是名字的一部分
_TAIL_PAREN = re.compile(r"[（(][^（）()]{1,10}[）)]\s*$")


@dataclass(slots=True)
class ResolveOutcome:
    """一次补全的结果。"""

    name: str
    """建议使用的名字（补全成功就是完整名，否则是原名）。"""

    candidates: list[str] = field(default_factory=list)
    """其它相近的完整名，交给用户一键切换。"""

    source: str = ""
    """命中的数据源代码：moegirl / steam / vndb / cache。"""

    filled: bool = False
    """名字是否真的被改变了。"""

    note: str = ""
    """给人看的一句话说明。"""

    @property
    def source_label(self) -> str:
        return _SOURCE_LABELS.get(self.source, "")


# ---------------------------------------------------------------- 文本工具


def _norm(text: str) -> str:
    """归一化：全角转半角、去空白、去中英文标点、小写。"""
    lowered = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[\s·・\-—_/\\,，.。、:：!！?？'\"“”‘’()（）]", "", lowered)


def _strip_tail_paren(name: str) -> str:
    """去掉条目名尾部的消歧义括号。"""
    return _TAIL_PAREN.sub("", name).strip()


def _worth_lookup(name: str, *, truncated: bool, force: bool) -> bool:
    """判断这个名字值不值得联网查。

    名字已经又长又完整（"塞尔达传说 王国之泪"）时去查纯属浪费请求，
    也容易被别的条目覆盖掉正确结果。
    """
    if force:
        return True
    if truncated:
        return True
    return len(_norm(name)) <= 6


def _score(query: str, candidate: str) -> float:
    """查询词和候选名的相似度（0–1）。

    只认「前缀补全」和「包含」两种关系：候选比查询词还短，说明它不可能
    是这次截断的补全，直接判 0。
    """
    q, c = _norm(query), _norm(candidate)
    if not q or not c:
        return 0.0
    if c == q:
        base = 1.0
    elif c.startswith(q):
        # 补得越多越不确定，轻微扣分
        base = 0.94 - min(0.18, (len(c) - len(q)) * 0.03)
    elif q in c:
        base = 0.74
    else:
        return 0.0

    if looks_like_list_entry(c):
        base *= 0.45
    if len(c) > 40:
        base *= 0.6
    return round(base, 3)


def _cross_support(candidate: str, others: Sequence[str]) -> bool:
    """候选名是否被别的源「包含」——多库同时命中，可信度更高。

    例：萌娘给出「三位一体」，Steam 返回「三位一体！超異常混沌賭博遊戯～…」，
    后者以前者开头，说明这个名字确实指向一部作品。
    """
    head = _norm(candidate)
    if len(head) < 4:
        return False
    for other in others:
        other_norm = _norm(other)
        if other_norm == head:
            continue
        if other_norm.startswith(head):
            return True
    return False


# ---------------------------------------------------------------- 服务


class TitleResolver:
    """联网补全被截断的名字，结果落本地缓存。"""

    def __init__(
        self,
        lookups: LookupRepository,
        *,
        online: bool = True,
        timeout: float = 3.5,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._lookups = lookups
        self._online = online
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = client
        self._owns_client = client is None
        # 一个 AsyncSession 不允许并发使用。名称补全是并发跑的，
        # 但缓存读写必须串行——HTTP 部分照样并发，只有碰数据库的那两行排队。
        self._db_lock = asyncio.Lock()

    async def aclose(self) -> None:
        """释放自建的 HTTP 连接（外部传入的 client 由调用方负责）。"""
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=True,
                headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            )
        return self._client

    # ---------------- 对外 ----------------
    async def resolve(
        self,
        name: str,
        *,
        truncated: bool = False,
        force: bool = False,
    ) -> ResolveOutcome:
        """查一个名字的完整写法。

        Args:
            name: 清洗后的名字（可能被截断）。
            truncated: 原始标题是否被省略号截断。
            force: 用户手动点「重新查」时为 True，跳过「名字够长就不查」的省流逻辑。

        Returns:
            ``ResolveOutcome``；任何失败都退化成「原名 + 空候选」，不抛异常。
        """
        clean_name = _strip_tail_paren(name).strip()
        if not clean_name:
            return ResolveOutcome(name=name)

        # 1) 缓存
        async with self._db_lock:
            cached = await self._lookups.get(_norm(clean_name))
        if cached is not None and days_since(cached.updated_at) <= _CACHE_DAYS:
            return self._from_cache(clean_name, cached.best, cached.candidates, cached.source)

        if not self._online or not _worth_lookup(clean_name, truncated=truncated, force=force):
            return ResolveOutcome(name=clean_name)

        # 2) 联网
        groups = await self._search(clean_name)
        best, candidates, source = self._pick(clean_name, groups)
        if not best and not candidates:
            return ResolveOutcome(name=clean_name, source=source)

        # 3) 落缓存（失败不影响本次结果）
        try:
            async with self._db_lock:
                await self._lookups.upsert(
                    keyword=_norm(clean_name),
                    best=best,
                    candidates=candidates,
                    source=source,
                )
        except Exception:  # pragma: no cover - 缓存写失败不该阻断导入
            logger.warning("写入名称缓存失败：%s", clean_name, exc_info=True)

        return self._outcome(clean_name, best, candidates, source)

    # ---------------- 结果组装 ----------------
    def _from_cache(
        self, name: str, best: str, candidates: list[str], source: str
    ) -> ResolveOutcome:
        return self._outcome(name, best, candidates, "cache" if source else "")

    def _outcome(self, name: str, best: str, candidates: list[str], source: str) -> ResolveOutcome:
        filled = bool(best) and _norm(best) != _norm(name)
        others = [c for c in candidates if _norm(c) != _norm(best or name)]
        label = _SOURCE_LABELS.get(source, "")
        note = ""
        if filled:
            note = f"已按{label or '公开资料库'}补全"
        elif others:
            note = f"有 {len(others)} 个相近条目，可点选"
        elif label:
            note = f"已核对{label}，名字完整"
        return ResolveOutcome(
            name=best or name,
            candidates=others[:_MAX_CANDIDATES],
            source=source,
            filled=filled,
            note=note,
        )

    # ---------------- 打分选优 ----------------
    def _pick(self, query: str, groups: list[tuple[str, list[str]]]) -> tuple[str, list[str], str]:
        """从多源结果里挑最佳名 + 候选名。"""
        flat: list[tuple[str, str]] = []  # (source, name)
        for source, names in groups:
            for item in names:
                cleaned = _strip_tail_paren(item)
                if not cleaned or len(cleaned) > 60:
                    continue
                if "/" in cleaned:  # 萌娘的章节子页面（"黑神话：悟空/头目"）
                    continue
                flat.append((source, cleaned))

        if not flat:
            return "", [], ""

        all_names = [name for _, name in flat]
        query_norm = _norm(query)
        # 查询词本身就是一个完整条目名时，说明信息是完整的：
        # 拿「月姬」去查会返回「月姬 -A piece of blue glass moon-」等具体作，
        # 但用户买的到底是哪一作我们并不知道，硬替换等于替他猜。
        exact_hit = any(_norm(name) == query_norm for name in all_names)
        # 多个候选都以查询词开头、却没有一个精确相等 → 查询词是「系列名」
        # （"塞尔达传说" → 织梦岛 / 时之笛 / 王国之泪…），同样不能替他挑。
        is_series = (
            not exact_hit
            and sum(1 for name in all_names if _norm(name).startswith(query_norm)) >= 2
        )

        scored: list[tuple[float, str, str]] = []
        for source, candidate in flat:
            score = _score(query, candidate)
            if score <= 0:
                continue
            if _cross_support(candidate, all_names):
                score = round(score + 0.12, 3)
            scored.append((score, source, candidate))

        if not scored:
            return "", [], ""

        scored.sort(key=lambda item: (-item[0], len(item[2])))

        best_name, best_source = "", ""
        if not exact_hit and not is_series:
            best_score, best_source, best_name = scored[0]
            if best_score < _ACCEPT_SCORE:
                best_name, best_source = "", ""
        else:
            # 名字没改，但要记下「是查过的」——前端据此显示「已核对」
            best_source = scored[0][1]

        candidates: list[str] = []
        seen: set[str] = {_norm(best_name or query)}
        for score, _, candidate in scored:
            if score < _LIST_SCORE:
                break
            key = _norm(candidate)
            if key in seen:
                continue
            seen.add(key)
            candidates.append(candidate)
            if len(candidates) >= _MAX_CANDIDATES:
                break

        return best_name, candidates, best_source

    # ---------------- 各数据源 ----------------
    async def _search(self, keyword: str) -> list[tuple[str, list[str]]]:
        """查所有源；带空格的名字查空时，去掉空格再试一次。"""
        groups = await self._search_once(keyword)
        if not groups and " " in keyword:
            # MediaWiki 的全文检索会把空格当「同时出现」，把 "月姬 表线" 搜成空集
            groups = await self._search_once(keyword.replace(" ", ""))
        return groups

    async def _search_once(self, keyword: str) -> list[tuple[str, list[str]]]:
        """按「萌娘 → Steam → VNDB」顺序查，命中足够好就提前收工。"""
        groups: list[tuple[str, list[str]]] = []

        moegirl = await self._fetch("moegirl", self._search_moegirl, keyword)
        if moegirl:
            groups.append(("moegirl", moegirl))
            # 已经有高置信命中，不用再打另外两个接口
            if max((_score(keyword, name) for name in moegirl), default=0.0) >= 0.85:
                return groups

        steam = await self._fetch("steam", self._search_steam, keyword)
        if steam:
            groups.append(("steam", steam))

        vndb = await self._fetch("vndb", self._search_vndb, keyword)
        if vndb:
            groups.append(("vndb", vndb))

        return groups

    async def _fetch(self, label: str, func, keyword: str) -> list[str]:
        """跑一个数据源，失败只记日志。"""
        try:
            return await func(keyword)
        except (httpx.HTTPError, ValueError) as exc:
            logger.info(
                "名称补全源 %s 查询失败（%s）：%s %s",
                label,
                keyword,
                type(exc).__name__,
                exc,
            )
            return []
        except Exception:  # pragma: no cover - 数据源返回结构变了也不能崩
            logger.warning("名称补全源 %s 异常", label, exc_info=True)
            return []

    async def _search_moegirl(self, keyword: str) -> list[str]:
        resp = await self._http().get(
            _MOEGIRL_API,
            params={
                "action": "opensearch",
                "search": keyword,
                "limit": 8,
                "format": "json",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
            return []
        return [str(item) for item in data[1]][:8]

    async def _search_steam(self, keyword: str) -> list[str]:
        resp = await self._http().get(
            _STEAM_API,
            params={"term": keyword, "cc": "cn", "l": "zh"},
        )
        resp.raise_for_status()
        data = resp.json()
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            return []
        return [str(item["name"]) for item in items if item.get("name")][:8]

    async def _search_vndb(self, keyword: str) -> list[str]:
        resp = await self._http().post(
            _VNDB_API,
            json={
                "filters": ["search", "=", keyword],
                "fields": "title,alttitle,titles{title,lang}",
                "results": 5,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            return []

        names: list[str] = []
        for item in results:
            # 优先中文标题，其次日文原名，最后罗马字
            zh = [
                t.get("title", "")
                for t in item.get("titles") or []
                if str(t.get("lang", "")).startswith("zh")
            ]
            options = (zh[0] if zh else "", item.get("alttitle") or "", item.get("title") or "")
            for candidate in options:
                if candidate:
                    names.append(str(candidate))
                    break
        return names[:5]
