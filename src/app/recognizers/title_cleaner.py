"""把 OCR 拼出来的商品标题，清洗成能进账本的资产名。

截图导出的标题长这样：

    任天堂Switch游戏卡带NS 塞尔...        ¥313

里面混着品牌（任天堂）、渠道（Switch）、品类（游戏卡带）、平台（NS），
真正有用的只剩「塞尔」——而且还被 App 用省略号截断了。

本模块只做**确定性的文本手术**，全程不联网：

1. 摘掉尾部截断符（``...`` / ``…`` / OCR 把省略号认成的 ``.V``）；
2. 认平台（NS / NS2 / PS5 / PS4 / PSV / XBOX / PC），单独成字段；
3. 循环剥离品牌、品类、平台、成色、版本、营销词，得到商品本名；
4. 名字太短或已截断时，查本地别名表补成通行译名。

被截断、又不在别名表里的名字（长尾作品），交给
``services.title_resolver`` 联网查候选——本模块不做任何 IO。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .game_aliases import PROTECTED_TITLES, hint_for

# ---------------------------------------------------------------- 平台

# 平台代号 → 展示名。前端下拉也按这个顺序排。
PLATFORM_LABELS: dict[str, str] = {
    "NS": "Switch",
    "NS2": "Switch 2",
    "PS5": "PlayStation 5",
    "PS4": "PlayStation 4",
    "PSV": "PS Vita",
    "XBOX": "Xbox",
    "PC": "PC",
}

# 顺序即优先级：NS2 必须排在 NS 之前，否则 "NS2" 会先被 "NS" 吃掉。
# OCR 出来的大小写照抄，一律按小写匹配。
_PLATFORM_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("NS2", re.compile(r"(?:switch\s*2|switch2|ns\s*2|ns2|任天堂\s*switch\s*2)")),
    ("PS5", re.compile(r"(?:ps\s*5|ps5|playstation\s*5)")),
    ("PS4", re.compile(r"(?:ps\s*4|ps4|playstation\s*4)")),
    ("PSV", re.compile(r"(?:ps\s*vita|psvita|psv|playstation\s*vita)")),
    ("XBOX", re.compile(r"(?:xbox|series\s*[xs]\b)")),
    ("PC", re.compile(r"(?:(?<![a-z0-9])pc(?![a-z0-9])|steam|epic)")),
    # 「任天堂」单独出现时基本可以确定是 Switch 系卡带（主机也走这条，无伤）
    ("NS", re.compile(r"(?:switch|(?<![a-z0-9])ns(?![a-z0-9])|任天堂|nintendo|oled|lite)")),
)

# ---------------------------------------------------------------- 噪声词

# 前缀噪声，按「长的在前」手工排好序：循环剥离时每轮取第一个命中项，
# 就能保证 "游戏卡带" 不会被 "游戏" 抢先、"NS2" 不会被 "NS" 抢先。
_NOISE_PREFIXES: tuple[str, ...] = (
    # 品牌 / 渠道（带 "2" 的变体必须排在最前，否则会剩一个孤零零的 "2"）
    "nintendo switch 2",
    "任天堂 switch 2",
    "nintendo switch",
    "任天堂switch",
    "switch 2",
    "switch2",
    "ns2",
    "任天堂",
    "nintendo",
    # 品类
    "游戏卡带",
    "游戏软件",
    "游戏光盘",
    "游戏光碟",
    "游戏本体",
    "游戏",
    "卡带",
    "实体版",
    "实体盘",
    "实体游戏",
    "光盘",
    "光碟",
    "实体",
    # 平台
    "switch",
    "ps5",
    "ps4",
    "psv",
    "xbox",
    "ns",
    # 成色
    "全新未拆封",
    "全新未拆",
    "全新仅拆",
    "全新",
    "未拆封",
    "未拆",
    "仅拆封",
    "已拆封",
    "几乎全新",
    "基本全新",
    "二手",
    "九成新",
    "八成新",
    "95新",
    "98新",
    "99新",
    "现货",
    # 版本 / 语言
    "简体中文",
    "繁体中文",
    "中文版",
    "港版",
    "日版",
    "国行",
    "美版",
    "欧版",
    "台版",
    "韩版",
    "中文",
    "正版",
    "行货",
    # 营销词
    "包邮",
    "顺丰",
    "秒发",
)

_SEP = " \t\u3000:：,，.。、;；·-—_|/\\'\"“”‘’"

# 后缀噪声：版本、成色、语言、渠道、平台。
# 二手标题常写成「红色沙漠 ps5 港版首发」，只剥前缀会剩一长串尾巴。
# 同样按长度降序，保证「港版首发」不被「港版」抢先。
_NOISE_SUFFIXES: tuple[str, ...] = (
    "导演剪辑版",
    "简体中文",
    "繁体中文",
    "港版首发",
    "国行首发",
    "全新未拆封",
    "全新未拆",
    "年度版",
    "完整版",
    "完全版",
    "豪华版",
    "终极版",
    "典藏版",
    "限定版",
    "收藏版",
    "标准版",
    "普通版",
    "加强版",
    "重制版",
    "复刻版",
    "首发版",
    "未拆封",
    "亚太版",
    "中文版",
    "首发",
    "中文",
    "简中",
    "繁中",
    "港版",
    "日版",
    "国行",
    "美版",
    "欧版",
    "台版",
    "韩版",
    "全新",
    "未拆",
    "二手",
    "盒装",
    "裸卡",
    "包邮",
    "现货",
    "顺丰",
    "秒发",
    # 品类（有时会写在标题末尾："… 重制版 光盘"）
    "光盘",
    "光碟",
    "卡带",
    "实体版",
    "实体",
    "switch",
    "ns2",
    "ns",
    "ps5",
    "ps4",
    "psv",
    "xbox",
)

# 剥完之后如果只剩一个噪声词（"港版"），说明原标题根本没写商品名
_ALL_NOISE = {word.casefold() for word in (*_NOISE_PREFIXES, *_NOISE_SUFFIXES)}

# 尾部截断符：省略号、重复点、破折号
_TRUNC_TAIL = re.compile(r"(?:[.．]{2,}|…+|。{2,}|-{3,}|_{3,})[^\w]*$")
# OCR 常把「…」认成带点的 V（"塞尔.V"）
_TRUNC_DOT_V = re.compile(r"[.．·]\s*[Vv]\s*$")
# 中文后面孤零零一个 V，多半也是省略号（"深夜V"）；"GTA V" 这种前面是空格的不动
_TRUNC_CJK_V = re.compile(r"(?<=[^\x00-\x7f])[Vv]\s*$")

# 名字里出现这些词说明补错方向了（条目名 / 导航页，不是作品）
_NOT_A_TITLE = ("列表", "分类", "消歧义", "条目", "系列", "作品集")


@dataclass(slots=True)
class CleanedTitle:
    """清洗结果。"""

    name: str
    """剥完噪声的商品本名（可能已被别名表补全，也可能仍被截断）。"""

    platform: str
    """NS / NS2 / PS5 / PS4 / PSV / XBOX / PC，识别不出为空串。"""

    truncated: bool
    """原始标题是否被省略号截断（说明名字可能不完整）。"""

    alias_filled: bool = False
    """名字是不是靠本地别名表补成完整名的（补过就不该再提示「可能不完整」）。"""

    @property
    def platform_label(self) -> str:
        """给人看的平台名；没识别出来时明确说「未识别」。"""
        return PLATFORM_LABELS.get(self.platform, "") if self.platform else ""

    def describe(self) -> str:
        """一行式说明，用于日志和错误提示。"""
        platform = self.platform or "未知平台"
        tail = "（名称可能不完整）" if self.truncated else ""
        return f"{self.name} · {platform}{tail}"


# ---------------------------------------------------------------- 基础工具


def normalize(text: str) -> str:
    """全角转半角、压掉多余空白。"""
    return " ".join(unicodedata.normalize("NFKC", text).split())


def detect_platform(title: str) -> str:
    """从标题里认平台代号，认不出返回空串。"""
    low = title.lower()
    for code, pattern in _PLATFORM_RULES:
        if pattern.search(low):
            return code
    return ""


def is_truncated(title: str) -> bool:
    """标题是不是被 App 用省略号截断了。

    注意这里**不能**顺手 rstrip 掉 ``.``——省略号本来就是点，剥掉就判不出来了。
    """
    text = normalize(title).rstrip(" \t\u3000")
    return bool(_TRUNC_TAIL.search(text) or _TRUNC_DOT_V.search(text) or _TRUNC_CJK_V.search(text))


def _drop_truncation_marks(text: str) -> str:
    """摘掉尾部的 ``...`` / ``…`` / ``.V``，保留名字本体。"""
    cleaned = _TRUNC_TAIL.sub("", text)
    cleaned = _TRUNC_DOT_V.sub("", cleaned)
    cleaned = _TRUNC_CJK_V.sub("", cleaned)
    return cleaned.rstrip(_SEP)


def _strip_one(text: str) -> str:
    """剥掉一个前缀噪声词；没得剥就原样返回。"""
    if any(text.startswith(word) for word in PROTECTED_TITLES):
        return text

    low = text.lower()
    for word in _NOISE_PREFIXES:
        if not low.startswith(word):
            continue
        rest = text[len(word) :].lstrip(_SEP)
        # 剥完只剩一两个字，说明这个词是名字的一部分（"游戏王" → "王"）
        if len(rest) < 2:
            continue
        return rest
    return text


def _strip_suffix_one(text: str) -> str:
    """剥掉一个后缀噪声词；没得剥就原样返回。"""
    low = text.lower()
    for word in _NOISE_SUFFIXES:
        if not low.endswith(word):
            continue
        rest = text[: len(text) - len(word)].rstrip(_SEP)
        if len(rest) < 2:
            continue
        return rest
    return text


def strip_noise(title: str) -> str:
    """循环剥前缀 + 后缀噪声，直到剥不动为止。

    前后交替剥：剥掉后缀可能露出新的前缀（"二手 塞尔达 港版"），
    所以外层再来一轮，最多 8 轮防死循环。
    """
    text = normalize(title)
    for _ in range(8):
        prev = text
        for _ in range(10):
            stripped = _strip_one(text)
            if stripped == text:
                break
            text = stripped
        for _ in range(10):
            stripped = _strip_suffix_one(text)
            if stripped == text:
                break
            text = stripped
        if text == prev:
            break
    return text.strip(_SEP)


def looks_like_list_entry(name: str) -> bool:
    """候选名像不像「系列列表 / 消歧义页」而不是一部作品。"""
    return any(word in name for word in _NOT_A_TITLE)


# ---------------------------------------------------------------- 对外入口


def clean(title: str) -> CleanedTitle:
    """把一条原始标题清洗成 (名称, 平台, 是否截断)。

    例::

        >>> clean("任天堂Switch游戏卡带NS 塞尔...")
        CleanedTitle(name='塞尔达传说', platform='NS', truncated=True)
        >>> clean("任天堂 游戏卡带NS三位")
        CleanedTitle(name='三位一体', platform='NS', truncated=False)
    """
    raw = normalize(title)
    truncated = is_truncated(raw)
    platform = detect_platform(raw)

    # 先把尾部省略号摘掉，免得 ".V" 被当成名字的一部分黏在后面
    name = _drop_truncation_marks(raw) if truncated else raw
    name = strip_noise(name)
    name = name.strip(_SEP)

    # 剥到只剩一个噪声词（"港版"）说明原标题没写商品名，别拿它当资产名
    if name.casefold() in _ALL_NOISE:
        return CleanedTitle(name="", platform=platform, truncated=truncated)

    # 别名表：只在名字很短时启用，避免把完整长名压短
    hinted = hint_for(name)
    alias_filled = hinted is not None
    if hinted is not None:
        name = hinted

    return CleanedTitle(
        name=name,
        platform=platform,
        truncated=truncated,
        alias_filled=alias_filled,
    )
