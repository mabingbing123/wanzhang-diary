"""各平台商品链接的识别与校验。

为什么单独拎出来：``绑链接`` 这件事要同时被三处用——绑定接口校验、
采集器挑站点、前端提示文案。口径必须只有一份，否则三处会各说各的。

只做**字符串层面的判断**，不发请求、不解析页面，因此是纯函数、好测。
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Sequence

# 平台 → 域名后缀。顺序有意义：``2.taobao.com`` 是闲鱼老域名，
# 必须排在 ``taobao.com`` 前面，否则闲鱼链接会被认成淘宝。
PLATFORM_HOSTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("闲鱼", ("goofish.com", "2.taobao.com", "s.2.taobao.com")),
    ("淘宝", ("taobao.com", "tmall.com", "tmall.hk")),
    ("京东", ("jd.com", "jd.hk", "3.cn")),
    ("拼多多", ("yangkeduo.com", "pinduoduo.com")),
)

# 搜索页的特征路径 / 主机：绑上去等于没绑（搜索页正是风控最狠的地方），
# 所以直接拦掉，并告诉用户该复制哪一个地址。
_SEARCH_HINTS = (
    "/search",
    "search.",
    "s.taobao.com",
    "list.tmall.com",
    "suning",
    "search_result.html",
    "/sou",
)

_URL_IN_TEXT = re.compile(r"https?://[^\s，,、）)】\]\"'<>]+", re.IGNORECASE)


def extract_url(text: str) -> str | None:
    """从一段文字里抠出第一个 http(s) 链接。

    手机端「分享 → 复制链接」往往带一坨说明文字（「【闲鱼】… 点击链接直接打开」），
    用户直接粘进输入框很正常，这里替他剥干净。
    """
    if not text:
        return None
    raw = text.strip()
    match = _URL_IN_TEXT.search(raw)
    if match:
        return match.group(0).rstrip("。.,；;")
    # 没写协议头的裸域名，补一个 https:// 再试
    if re.match(r"^[\w.-]+\.[a-z]{2,}/", raw, re.IGNORECASE):
        return "https://" + raw
    return None


def host_of(url: str) -> str:
    """取主机名（小写、去掉端口）。"""
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return host.lower()


def detect_platform(url: str) -> str | None:
    """按域名判断这条链接属于哪个平台；认不出返回 ``None``。"""
    host = host_of(url)
    if not host:
        return None
    for platform, suffixes in PLATFORM_HOSTS:
        for suffix in suffixes:
            if host == suffix or host.endswith("." + suffix):
                return platform
    return None


def looks_like_search_page(url: str) -> bool:
    """这条链接是不是搜索结果页（而不是某一件商品）。"""
    low = url.lower()
    return any(hint in low for hint in _SEARCH_HINTS)


def extract_item_id(url: str) -> str | None:
    """抠出商品 ID，便于日志与去重时看同一件东西。

    四家的参数名各不相同：淘宝/闲鱼 ``id``、京东在路径里、拼多多 ``goods_id``。
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    query = urllib.parse.parse_qs(parts.query)

    for key in ("id", "goods_id", "itemId", "item_id"):
        values = query.get(key)
        if values and values[0].isdigit():
            return values[0]

    # 京东：item.jd.com/100012043978.html
    match = re.search(r"/(\d{6,})\.html", parts.path)
    return match.group(1) if match else None


def normalize(
    text: str, platform: str | None = None, allowed: Sequence[str] | None = None
) -> tuple[str, str]:
    """把用户粘进来的东西规整成 ``(platform, url)``。

    Args:
        text: 用户粘的一坨东西（可以带分享文案）。
        platform: 用户在下拉里选的平台；留空则按域名识别。
        allowed: 当前启用的平台白名单。给定时，识别出的平台不在名单里直接拒绝
            ——现在只打通淘宝，绑京东链接会明确告知「已关闭」，而不是存进库里
            却永远采不到价。

    Raises:
        ValueError: 抠不出链接、平台认不出、平台已关闭、或给的是搜索页。
            错误信息是直接给用户看的一句话，所以写具体。
    """
    url = extract_url(text)
    if not url:
        raise ValueError("没找到链接。请把商品页地址栏里的网址整条粘进来。")

    detected = detect_platform(url)
    if detected is None:
        raise ValueError(
            "这条链接不属于淘宝 / 京东 / 拼多多 / 闲鱼，认不出平台。"
            "如果你要记别的店（老猎人、闪金这类），直接在表格里手动录价。"
        )
    if platform and platform != detected:
        raise ValueError(f"你选的是「{platform}」，但这条链接看起来是「{detected}」的。")
    if allowed is not None and detected not in allowed:
        raise ValueError(
            f"「{detected}」这个平台现在是关闭的，当前只开通了：{' / '.join(allowed) or '（无）'}。"
            "要开就在 config.py 的 enabled_platforms 里把它加回去，改完重启服务。"
        )

    if looks_like_search_page(url):
        raise ValueError(
            "这是**搜索结果页**，不是某一件商品。"
            "请在结果里点进那件商品，再复制商品页的地址（形如 item.jd.com/123456.html）。"
        )

    # 去掉跟踪参数之外的东西没必要动，保留原样最安全（有的站签名在 query 里）
    return detected, url
