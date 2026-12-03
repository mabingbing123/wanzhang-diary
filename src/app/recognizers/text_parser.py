"""从 OCR 文本行里解析出「商品 + 成本价」。

**为什么用「价格锚点」而不是做完整版面分析**

截图里的购物列表永远是「左边商品信息 / 右边价格」，价格是最可靠、最不歧义的锚点。
找到价格行，再沿垂直方向把「左边界对齐、行距连续」的文本行拼成标题，
比训练版面模型简单一个数量级，也不依赖某个 App 的具体界面结构。

实测（闲鱼「买到的宝贝」列表截图）能正确还原：

- 「基本全新 红色沙漠ps5 港版首发 / Day One Edit」→ ¥248
- 「全新未拆封：Switch 动物迷城 / Back to the」→ ¥358（标题被截断也照样还原）
- 过滤掉「百度网盘Svip日卡 ¥3.28」这类虚拟商品

识别本身不追求 100% 准确——结果会进入**人工确认表格**，用户改两下就能导入，
比追求「全自动但偶发记错账」务实得多。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .base import OcrLine, OcrResult

# ---------------------------------------------------------------- 正则与常量

# 价格 token：¥248.00 / ￥1150.00 / ¥248.db（OCR 把 00 认成 db 也要能救回来）
_PRICE_TOKEN = re.compile(r"[¥￥]\s*([0-9][0-9,]*(?:[.．][0-9]{1,2}|[.．][A-Za-z]{1,2})?)")
# 没有货币符号、但形如 248.00 且靠右对齐的，也当价格
_BARE_PRICE = re.compile(r"^[0-9][0-9,]*[.．][0-9]{2}$")

_TRIM_CHARS = " \t\u3000:：,，.。、;；·-—_|/\\'\"“”‘’"

# 界面文案：出现在价格附近但不是商品标题
_NOISE_KEYWORDS = (
    "交易成功",
    "交易关闭",
    "待付款",
    "待发货",
    "待收货",
    "待评价",
    "退款中",
    "退款",
    "联系卖",
    "查看评价",
    "去评价",
    "去看看",
    "再次购买",
    "立即购买",
    "立即付款",
    "更多",
    "其他订单",
    "筛选",
    "搜索",
    "加入购物车",
    "确认收货",
    "删除订单",
)

# 服务标签（"10分钟发货""描述不符全额退"），长得像标题但其实是徽章
_NOISE_CONTAINS = (
    "分钟发货",
    "全额退",
    "无理由",
    "假一赔",
    "极速退款",
    "退货包运费",
    "验货宝",
    "官方验",
    "支持花呗",
    "分期免息",
)

# 虚拟商品：不是实体游戏 / 主机，直接过滤
_VIRTUAL_WORDS = (
    "会员",
    "vip",
    "svip",
    "点卡",
    "充值",
    "卡券",
    "券",
    "网盘",
    "日卡",
    "月卡",
    "年卡",
    "季卡",
    "周卡",
    "代充",
    "兑换码",
    "激活码",
    "账号",
    "共享号",
    "加速器",
    "云游戏",
    "红包",
    "话费",
    "流量",
    "皮肤",
    "道具",
    "dlc",
    "订阅",
    "保险",
    "押金",
    "运费",
    "租号",
    "教程",
    "课程",
    "电子卡",
    "密匙",
    "key",
)

# 主机本体
_CONSOLE_WORDS = (
    "主机",
    "掌机",
    "游戏机",
    "光驱版",
    "数字版主机",
    "串流",
    "portal",
    "oled",
    "lite",
    "一体机",
    "机身",
    "套装",
    "pro主机",
    "switch oled",
)

# 数码设备（App 支持 device 类别，值得记账）
_DEVICE_WORDS = (
    "手柄",
    "耳机",
    "鼠标",
    "键盘",
    "方向盘",
    "显示器",
    "摄像头",
    "音箱",
    "麦克风",
    "内存卡",
    "扩展坞",
    "摇杆",
    "掌上电脑",
    "vr",
    "头显",
    "平板",
)

# 周边配件：不是资产本体
_ACCESSORY_WORDS = (
    "收纳包",
    "收纳盒",
    "收纳",
    "硬壳",
    "保护壳",
    "保护套",
    "保护膜",
    "钢化膜",
    "贴膜",
    "手柄套",
    "摇杆帽",
    "硅胶",
    "支架",
    "数据线",
    "充电线",
    "充电器",
    "座充",
    "散热",
    "外壳",
    "贴纸",
    "挂件",
    "手办",
    "摆件",
    "背包",
    "单肩包",
    "防尘",
    "卡套",
    "卡盒",
    "鼠标垫",
    "摇杆套",
)

# 一眼能看出是游戏的描述词
_GAME_WORDS = (
    "游戏",
    "卡带",
    "光盘",
    "光碟",
    "实体",
    "首发",
    "港版",
    "国行",
    "日版",
    "美版",
    "欧版",
    "中文",
    "年度版",
    "完整版",
    "限定",
    "典藏",
    "day one",
    "盒装",
    "未拆",
    "全新",
    "版",
)

# 标题前的成色 / 营销话术，导入时去掉更干净
_CONDITION_PREFIXES = (
    "全新未拆封",
    "全新未拆",
    "全新仅拆",
    "全新",
    "未拆封",
    "未拆",
    "几乎全新",
    "基本全新",
    "仅拆封",
    "已拆封",
    "二手",
    "九成新",
    "八成新",
    "95新",
    "98新",
    "99新",
    "现货",
    "包邮",
    "国行正品",
    "正品",
)

# 平台识别：顺序重要，NS2 必须在 NS 之前（统一忽略大小写，OCR 出来大小写很随意）
_PLATFORM_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("NS2", re.compile(r"(?:ns\s*2|switch\s*2|switch2|ns2|任天堂\s*switch\s*2)", re.I)),
    ("PS5", re.compile(r"(?:ps\s*5|ps5|playstation\s*5)", re.I)),
    ("PS4", re.compile(r"(?:ps\s*4|ps4|playstation\s*4)", re.I)),
    ("NS", re.compile(r"(?:switch|(?<![a-z0-9])ns(?![a-z0-9])|ns\s*oled|oled\s*(?:版|款))", re.I)),
    ("XBOX", re.compile(r"(?:xbox|series\s*[xs]\b)", re.I)),
    ("PC", re.compile(r"(?:(?<![a-z0-9])pc(?![a-z0-9])|steam|epic)", re.I)),
)

# 版面阈值
_MIN_PRICE_X_RATIO = 0.45  # 价格至少要在图片宽度 45% 之后
_TITLE_LEFT_RATIO = 0.16  # 标题左边界至少在这里（排除缩略图上的角标）
_MAX_EXTRA_LINES = 2  # 标题最多再往上/下补几行
_X_ALIGN_TOLERANCE = 48  # 补行时允许的左边界漂移（像素）


# ---------------------------------------------------------------- 数据结构


@dataclass(slots=True)
class PriceEvent:
    """一个「价格锚点」。"""

    cents: int
    cy: float
    height: float
    x_start: float
    inline_title: str  # 与价格同一行、位于价格左侧的文字
    line_index: int


@dataclass(slots=True)
class ParsedItem:
    """解析出的一件商品。"""

    name: str
    raw_title: str
    platform: str
    category: str
    cost_price: int
    keep: bool
    reason: str | None = None
    confidence: float = 0.0

    @property
    def is_game_or_hardware(self) -> bool:
        return self.keep


# ---------------------------------------------------------------- 文本工具


def _normalize(text: str) -> str:
    """全角转半角（￥→¥、．→.），并去掉首尾空白。"""
    return unicodedata.normalize("NFKC", text).strip()


def _cents(raw: str) -> int | None:
    """把价格文本转成「分」。识别不出合理范围时返回 None。"""
    value = raw.replace(",", "").replace("．", ".").strip()
    if not value:
        return None
    if "." in value:
        yuan_part, _, frac_part = value.partition(".")
        # 小数位被认成字母（"248.db"）时按 0 处理，不要凭空造出 248.xx
        frac_digits = "".join(ch for ch in frac_part if ch.isdigit())[:2].ljust(2, "0")
    else:
        yuan_part, frac_digits = value, "00"
    if not yuan_part.isdigit():
        return None
    cents = int(yuan_part) * 100 + int(frac_digits)
    if cents <= 0 or cents > 99_999_900:  # 上限约 100 万元，超出说明认错了
        return None
    return cents


def _is_noise(text: str) -> bool:
    clean = _normalize(text).strip(_TRIM_CHARS)
    if not clean:
        return True
    if any(clean.startswith(word) for word in _NOISE_KEYWORDS):
        return True
    return any(word in clean for word in _NOISE_CONTAINS)


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)


# ---------------------------------------------------------------- 第一步：找价格


def extract_prices(result: OcrResult) -> list[PriceEvent]:
    """找出所有价格锚点，按纵向位置排序。"""
    events: list[PriceEvent] = []

    for index, line in enumerate(result.lines):
        text = _normalize(line.text)
        if not text:
            continue

        match = _PRICE_TOKEN.search(text)
        if match is not None:
            span_start, span_end = match.span()
            cents = _cents(match.group(1))
        elif _BARE_PRICE.match(text):
            span_start = 0
            cents = _cents(text)
        else:
            continue

        if cents is None:
            continue

        # 按字符占比估算价格在行内的水平起点，用来切掉同一行左侧的标题
        ratio = span_start / max(len(text), 1)
        x_start = line.x0 + line.width * ratio
        if x_start < result.width * _MIN_PRICE_X_RATIO:
            continue  # 在左半边，多半是正文里的金额，不是列表价格

        inline = text[:span_start].strip(_TRIM_CHARS)
        events.append(
            PriceEvent(
                cents=cents,
                cy=line.cy,
                height=line.height,
                x_start=x_start,
                inline_title=inline,
                line_index=index,
            )
        )

    events.sort(key=lambda e: e.cy)
    return _merge_duplicate_events(events)


def _merge_duplicate_events(events: list[PriceEvent]) -> list[PriceEvent]:
    """同一行被识别出两个相同价格时合并（防止重复导入）。"""
    merged: list[PriceEvent] = []
    for event in events:
        if merged and abs(merged[-1].cy - event.cy) <= 10 and merged[-1].cents == event.cents:
            continue
        merged.append(event)
    return merged


# ---------------------------------------------------------------- 第二步：拼标题


def _collect_title(
    event: PriceEvent,
    result: OcrResult,
    used: set[int],
) -> list[str]:
    """取价格锚点左侧的文本行，拼成商品标题。"""
    band = max(event.height, 18) * 0.55
    seeds: list[tuple[int, OcrLine]] = []

    for index, line in enumerate(result.lines):
        if index == event.line_index or index in used:
            continue
        if line.is_price_like:
            continue
        if abs(line.cy - event.cy) > band:
            continue
        # 用「左边界」而不是「右边界」判断：标题被 … 截断时会一直写到价格边上，
        # 用右边界卡会把正常标题误杀（实测闲鱼截图就会踩到）。
        if line.x0 > event.x_start - 40:
            continue
        if line.x0 < result.width * _TITLE_LEFT_RATIO:
            continue  # 缩略图上的角标 / 封面字
        if _is_noise(line.text):
            continue
        seeds.append((index, line))

    seeds.sort(key=lambda pair: pair[1].cy)

    if not seeds:
        # 标题和价格黏在同一行（"…支持极速下载倍¥3.28"）时只剩行内文字
        return [event.inline_title] if event.inline_title else []

    collected: list[tuple[int, OcrLine]] = list(seeds)
    for index, _line in seeds:
        used.add(index)

    # 向上补行（最多 1 行：多数是标题被拦腰截断的上半句）
    extra_up = _grow(result, collected[0][1], direction=-1, used=used, limit=1)
    # 向下补行（最多 2 行：两行标题 + 副标题）
    extra_down = _grow(result, collected[-1][1], direction=1, used=used, limit=_MAX_EXTRA_LINES)

    ordered: list[OcrLine] = [*reversed(extra_up), *(line for _, line in collected), *extra_down]
    texts = [line.text for line in ordered]
    if event.inline_title:
        texts.append(event.inline_title)
    return texts


def _grow(
    result: OcrResult,
    start: OcrLine,
    *,
    direction: int,
    used: set[int],
    limit: int,
) -> list[OcrLine]:
    """从 ``start`` 出发，按「行距连续 + 左边界对齐」向上下扩展。"""
    picked: list[OcrLine] = []
    cursor = start

    for _ in range(limit):
        best: tuple[int, OcrLine] | None = None
        best_gap = float("inf")

        for index, line in enumerate(result.lines):
            if index in used or line.is_price_like:
                continue
            if direction > 0:
                gap = line.y0 - cursor.y1
                if gap < -8:
                    continue
            else:
                gap = cursor.y0 - line.y1
                if gap < -8:
                    continue
            if abs(gap) < best_gap:
                best, best_gap = (index, line), abs(gap)

        if best is None:
            break

        index, candidate = best
        # 行距过大 → 已经是下一件商品了
        if best_gap > max(cursor.height, candidate.height, 16) * 0.95 + 6:
            break
        # 左边界跑偏 → 不是同一段文字（比如卖家昵称、缩略图角标）
        if abs(candidate.x0 - start.x0) > _X_ALIGN_TOLERANCE:
            break
        if _is_noise(candidate.text):
            break

        picked.append(candidate)
        used.add(index)
        cursor = candidate

    return picked


# ---------------------------------------------------------------- 第三步：清洗与分类


def detect_platform(title: str) -> str:
    """从标题里识别平台代号，识别不出返回空串。"""
    low = title.lower()
    for code, pattern in _PLATFORM_RULES:
        if pattern.search(low):
            return code
    return ""


def _strip_platform(name: str, platform: str) -> str:
    """把平台代号从名称里摘出去（平台已经单独存字段了）。"""
    if not platform:
        return name
    for code, pattern in _PLATFORM_RULES:
        if code == platform:
            return pattern.sub(" ", name, count=1)
    return name


def _clean_name(title: str) -> str:
    """去掉成色前缀、平台代号、首尾标点，保留商品本名。"""
    name = _normalize(title)
    name = " ".join(name.split())

    for prefix in _CONDITION_PREFIXES:
        if name.startswith(prefix):
            name = name[len(prefix) :].lstrip(_TRIM_CHARS)
            break

    name = _strip_platform(name, detect_platform(name))
    name = name.strip(_TRIM_CHARS)
    name = " ".join(name.split())
    return name[:120]


def classify(title: str, platform: str) -> tuple[str, bool, str | None]:
    """判断这件东西是什么，以及是否该导入。

    Returns:
        ``(category, keep, reason)``；``reason`` 只在 ``keep=False`` 时有值。
    """
    low = title.lower()

    if _has(low, _VIRTUAL_WORDS):
        return "device", False, "虚拟商品 / 卡券，不是实体游戏或主机"
    if _has(low, _CONSOLE_WORDS):
        return "console", True, None
    if _has(low, _DEVICE_WORDS):
        return "device", True, None
    if _has(low, _ACCESSORY_WORDS):
        return "device", False, "周边配件，不是游戏本体或主机"
    if platform or _has(low, _GAME_WORDS):
        return "cartridge", True, None
    return "cartridge", False, "没看出是游戏还是主机，请手动确认"


def _confidence(category: str, platform: str, name: str, keep: bool) -> float:
    if not keep:
        return 0.35
    if len(name) < 3:
        return 0.45
    # 卡带靠平台关键词区分，主机/设备有明确关键词，置信度居中
    score = (0.92 if platform else 0.62) if category == "cartridge" else 0.85
    if len(name) > 48:  # 标题太长说明可能把多行粘在一起了
        score *= 0.75
    return round(score, 2)


# ---------------------------------------------------------------- 对外入口


def parse_items(result: OcrResult) -> list[ParsedItem]:
    """把一次 OCR 结果解析成商品列表（含被过滤项，交由用户确认）。"""
    if not result.lines:
        return []

    events = extract_prices(result)
    used: set[int] = {event.line_index for event in events}
    items: list[ParsedItem] = []

    for event in events:
        texts = _collect_title(event, result, used)
        raw_title = " ".join(t for t in texts if t).strip()
        if not raw_title:
            continue

        platform = detect_platform(raw_title)
        name = _clean_name(raw_title)
        if not name:
            continue

        category, keep, reason = classify(raw_title, platform)
        items.append(
            ParsedItem(
                name=name,
                raw_title=raw_title,
                platform=platform,
                category=category,
                cost_price=event.cents,
                keep=keep,
                reason=reason,
                confidence=_confidence(category, platform, name, keep),
            )
        )

    return _dedupe(items)


def _dedupe(items: list[ParsedItem]) -> list[ParsedItem]:
    """同一件商品被识别两次时只保留第一条。"""
    seen: set[tuple[str, int]] = set()
    unique: list[ParsedItem] = []
    for item in items:
        key = (item.name.lower(), item.cost_price)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique
