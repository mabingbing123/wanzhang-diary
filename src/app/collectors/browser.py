"""真实浏览器会话采集器。

和 ``public_page.py`` 的区别：

- ``public_page`` 是「无登录态的匿名访问」，四家电商都要登录或过验证码，等于空转；
- 本采集器用 **你自己的 Chromium 用户目录**（``data/browser-profile``），
  你先在里面扫码登录一次，之后每次查价沿用这份登录态。

边界（写死在设计里，不是可选项）：

- 不逆向、不改写站点的风控签名（``anti_content`` / ``sign`` / ``_m_h5_tk`` 之类），
  签名由页面自己的 JS 算，我们只读页面上已经渲染出来的价格；
- 不并发轰炸、不翻页批量抓，一次查询只开一个搜索页、只取首屏前几张卡片；
- 站点出现验证码 / 登录失效 → 立即停止该站，回报给用户，绝不尝试绕过。

因此本模块是「把你自己打开浏览器搜索的动作自动化」，而不是爬虫对抗。
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
import urllib.parse
from dataclasses import dataclass

from ..config import PROJECT_ROOT, settings
from .base import BaseCollector, CollectedQuote

# 浏览器用户目录：登录态、缓存都在这里。已在 .gitignore 里排除。
PROFILE_DIR = PROJECT_ROOT / "data" / "browser-profile"

# 明显不是「一件卡带/主机」的卡片文本，直接从候选里剔除，
# 否则最低价会被贴膜、租赁、维修这类结果拉偏。
_NOISE_WORDS = (
    "租赁",
    "租借",
    "维修",
    "配件",
    "保护壳",
    "保护套",
    "贴膜",
    "收纳",
    "支架",
    "包邮贴",
    "代拍",
    "代购服务",
)

_WAN = re.compile(r"(\d+(?:\.\d+)?)\s*万")
_CURRENCY = re.compile(r"[¥￥]\s*(\d+(?:\.\d{1,2})?)")
_YUAN = re.compile(r"(\d+(?:\.\d{1,2})?)\s*元")


@dataclass(frozen=True)
class SiteSpec:
    """一个电商站点的采集配置。

    ``card_selectors`` / ``price_selectors`` 都是候选列表：站点改版很勤，
    多写几套，命中哪套用哪套；全不命中就退回「整卡文本里抠价格」。
    """

    platform: str
    search_url: str
    card_selectors: tuple[str, ...]
    price_selectors: tuple[str, ...] = ()
    # 登录态判定：任一 (域名, cookie 名) 存在，就认为这个站已登录
    login_cookies: tuple[tuple[str, str], ...] = ()
    block_markers: tuple[str, ...] = (
        "验证码",
        "滑块",
        "安全验证",
        "访问受限",
        "非法访问",
        "亲，请登录",
        "请登录后",
        "登录后查看",
        "手机登录",
        "扫码登录",
    )
    max_items: int = 6


# 四家站点。选择器随站点改版会失效，失效时不会瞎猜——直接回报「没取到」，
# 需要重新对一遍页面结构（见 README「采集源维护」）。
SITES: tuple[SiteSpec, ...] = (
    SiteSpec(
        platform="淘宝",
        search_url="https://s.taobao.com/search?q={kw}",
        card_selectors=(
            'div[class*="Card--doubleCard"]',
            'div[class*="doubleCardWrapper"]',
            "#content_items_wrapper .item",
            'div[class*="itemWrapper"]',
        ),
        price_selectors=(
            '[class*="priceInt"]',
            '[class*="Price--priceText"]',
            ".price",
        ),
        login_cookies=((".taobao.com", "cookie2"), (".taobao.com", "_tb_token_")),
    ),
    SiteSpec(
        platform="京东",
        search_url="https://search.jd.com/Search?keyword={kw}&enc=utf-8",
        card_selectors=(
            "#J_goodsList li.gl-item",
            "#J_goodsList .gl-i-wrap",
            'div[class*="goodsItem"]',
        ),
        price_selectors=(
            ".p-price i",
            ".p-price",
            '[class*="price"]',
        ),
        login_cookies=((".jd.com", "thor"), (".jd.com", "pt_key")),
    ),
    SiteSpec(
        platform="拼多多",
        search_url="https://mobile.yangkeduo.com/search_result.html?search_key={kw}",
        card_selectors=(
            "div.goods-item",
            'div[class*="goodsItem"]',
            'a[href*="goods.html"]',
        ),
        price_selectors=(
            '[class*="goods-price"]',
            '[class*="price"]',
        ),
        login_cookies=((".yangkeduo.com", "PDDAccessToken"), (".pinduoduo.com", "PDDAccessToken")),
    ),
    SiteSpec(
        platform="闲鱼",
        search_url="https://www.goofish.com/search?q={kw}",
        card_selectors=(
            'div[class*="feeds-item"]',
            'div[class*="feed-card"]',
            'a[href*="item?id="]',
            'div[class*="item"]',
        ),
        price_selectors=(
            '[class*="price"]',
            '[class*="Price"]',
        ),
        login_cookies=((".goofish.com", "cookie2"), (".goofish.com", "_tb_token_")),
    ),
)


def playwright_available() -> bool:
    """可选依赖是否装了（没装就自动退回匿名采集器，不报错）。"""
    return importlib.util.find_spec("playwright") is not None


def _explain_launch_error(exc: Exception) -> str:
    """把 playwright 的报错翻成一句能照着做的话。"""
    if isinstance(exc, TimeoutError):
        return (
            f"浏览器 {int(settings.browser_launch_timeout)} 秒没起来："
            "多半是没有可用的桌面会话，或被安全软件拦了；先把 GPT_BROWSER_HEADLESS 设为 true 试试"
        )
    text = str(exc)
    if "Executable doesn't exist" in text:
        return "浏览器内核还没下载：执行 .venv\\Scripts\\python.exe -m playwright install chromium"
    low = text.lower()
    if "processsingleton" in low or "already in use" in low or "user data directory" in low:
        return "浏览器用户目录正被占用：先关掉「登录采集」窗口，再点查价"
    return "浏览器起不来：" + " ".join(text.split())[:160]


def _yuan_to_cents(yuan: float) -> int | None:
    """元 → 分，超出合理区间（1 ~ 100000 元）返回 None。"""
    if yuan < 1 or yuan > 100000:
        return None
    return int(round(yuan * 100))


def parse_price_cents(text: str) -> int | None:
    """从一段卡片文本里抠出价格，返回「分」。

    优先取带货币记号的数字（``¥285`` / ``285元``），这才是标价；
    没有记号才退回「第一个像价格的数字」，并先剔掉销量 / 评价这类干扰项
    （否则「月销 300 件」会被当成 300 块）。
    """
    if not text:
        return None

    s = text.replace(",", "").replace("，", "")
    s = re.sub(r"(月销|已售|已拼|销量)\s*\d+(?:\.\d+)?\s*万?", " ", s)
    s = re.sub(r"\d+\s*(?:人付款|人想买|条评价|件已售|人已买)", " ", s)

    for pattern in (_CURRENCY, _YUAN):
        for match in pattern.finditer(s):
            cents = _yuan_to_cents(float(match.group(1)))
            if cents is not None:
                return cents

    wan = _WAN.search(s)
    if wan:
        return _yuan_to_cents(float(wan.group(1)) * 10000)

    for raw in re.findall(r"\d+(?:\.\d{1,2})?", s):
        cents = _yuan_to_cents(float(raw))
        if cents is not None:
            return cents
    return None


def _compact(text: str) -> str:
    return re.sub(r"[\s\-_·:：,，。.、/|()（）\[\]【】]+", "", text or "")


def match_keyword(card_text: str, keyword: str) -> bool:
    """卡片文本是否确实是这件东西。

    规则偏宽松（站点的标题会加「中文」「现货」等前后缀），但必须有实质重合：
    整词命中，或某个 ≥3 字的关键片段命中。只靠价格乱取会把「贴膜」当卡带。
    """
    text = _compact(card_text)
    kw = _compact(keyword)
    if not text or not kw:
        return False
    if kw in text:
        return True

    for token in re.split(r"[\s·:：/|]+", keyword):
        token = _compact(token)
        if len(token) >= 3 and token in text:
            return True

    # 退一步：关键词里连续 4 个字出现在标题里，也认（应对标题插入别名的情况）
    return any(kw[i : i + 4] in text for i in range(len(kw) - 3))


def is_noise(card_text: str) -> bool:
    return any(word in (card_text or "") for word in _NOISE_WORDS)


def pick_price(card_texts: list[str], keyword: str) -> int | None:
    """从一堆卡片文本里挑出这件东西的报价（取最低）。

    纯函数，方便单测；浏览器部分只负责把卡片文本抓出来。
    """
    prices: list[int] = []
    for text in card_texts:
        if not text.strip() or is_noise(text):
            continue
        if keyword and not match_keyword(text, keyword):
            continue
        cents = parse_price_cents(text)
        if cents is not None:
            prices.append(cents)
    return min(prices) if prices else None


# 兜底取数：不管站点怎么改类名，商品卡片总是「一小块含价格的文字」。
# 只取最内层（子节点里没有更小的带价块），避免把整个列表容器当成一张卡片。
_FALLBACK_JS = """
() => {
  const hasPrice = (s) => /[\\u00a5\\uffe5]/.test(s) || /\\d+\\s*\\u5143/.test(s);
  const out = [];
  for (const node of document.querySelectorAll('a,div,li,section')) {
    const text = (node.innerText || '').trim();
    if (text.length < 6 || text.length > 220) continue;
    if (!hasPrice(text)) continue;
    let deeper = false;
    for (const child of node.children) {
      const childText = (child.innerText || '').trim();
      if (childText.length > 5 && hasPrice(childText)) { deeper = true; break; }
    }
    if (deeper) continue;
    out.push(text);
    if (out.length >= 80) break;
  }
  return out;
}
"""


class BrowserCollector(BaseCollector):
    """用你的登录态开真浏览器查价。"""

    name = "browser"

    def __init__(self, sites: tuple[SiteSpec, ...] | None = None) -> None:
        self.sites = sites if sites is not None else SITES
        # 本轮没登录 / 掉登录的站点，回报给上层提示「去登录一次」
        self.needs_login: set[str] = set()
        self.logged: set[str] = set()
        self._pw = None
        self._context = None
        self._fatal: str | None = None
        self._login_probed = False
        self._any_logged = False

    # --- 生命周期 ---------------------------------------------------------

    async def _ensure_context(self):
        """首次调用时拉起浏览器，同一轮查询里复用同一个 context。"""
        if self._context is not None:
            return self._context
        if self._fatal:
            raise RuntimeError(self._fatal)

        from playwright.async_api import async_playwright

        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            self._pw = await async_playwright().start()
            # 加超时：浏览器起不来时宁可这一轮报错，也不能把整个服务堵住
            self._context = await asyncio.wait_for(
                self._pw.chromium.launch_persistent_context(
                    user_data_dir=str(PROFILE_DIR),
                    headless=settings.browser_headless,
                    locale="zh-CN",
                    viewport={"width": 1440, "height": 900},
                ),
                timeout=settings.browser_launch_timeout,
            )
        except Exception as exc:  # noqa: BLE001  内核没装 / 被占用，给一句人话
            self._fatal = _explain_launch_error(exc)
            if self._pw is not None:
                await self._pw.stop()
                self._pw = None
            raise RuntimeError(self._fatal) from exc
        return self._context

    async def aclose(self) -> None:
        """一轮查询结束后关掉浏览器（不关就留着进程占内存）。"""
        if self._context is not None:
            try:
                await self._context.close()
            finally:
                self._context = None
        if self._pw is not None:
            try:
                await self._pw.stop()
            finally:
                self._pw = None

    # --- 登录态 -----------------------------------------------------------

    async def _is_logged_in(self, context, site: SiteSpec) -> bool:
        """看 cookie 里有没有该站的关键登录位。"""
        if not site.login_cookies:
            return True
        for domain, name in site.login_cookies:
            try:
                cookies = await context.cookies(f"https://{domain.lstrip('.')}/")
            except Exception:  # noqa: BLE001  取 cookie 失败就当没登录
                continue
            if any(c.get("name") == name and c.get("value") for c in cookies):
                return True
        return False

    # --- 采集 -------------------------------------------------------------

    async def collect(self, keyword: str) -> list[CollectedQuote]:
        context = await self._ensure_context()

        # 一个站都没登录时不必逐站打开页面（只会被弹到登录页），直接如实回报
        if not await self._any_logged_in(context):
            for site in self.sites:
                self.needs_login.add(site.platform)
            return []

        results: list[CollectedQuote] = []

        for site in self.sites:
            if not await self._is_logged_in(context, site):
                self.needs_login.add(site.platform)
                continue
            self.logged.add(site.platform)

            texts = await self._card_texts(context, site, keyword)
            price = pick_price(texts, keyword)
            if price is not None:
                results.append(
                    CollectedQuote(
                        merchant=site.platform,
                        price=price,
                        source=f"browser:{site.platform}",
                    )
                )
            await asyncio.sleep(settings.browser_site_delay)

        return results

    async def _any_logged_in(self, context) -> bool:
        """第一轮落盘前先看一眼：一个站都没登录就整轮短路。"""
        if self._login_probed:
            return self._any_logged
        self._any_logged = any([await self._is_logged_in(context, s) for s in self.sites])
        self._login_probed = True
        return self._any_logged

    async def _card_texts(self, context, site: SiteSpec, keyword: str) -> list[str]:
        """打开搜索页，把首屏商品卡片的文本抓出来。

        两层取法：先按已知的卡片选择器取；选择器全落空（站点改版 / 懒加载），
        就退到「页面上所有带价格记号的叶子块」——比追着类名改版跑更耐用。
        """
        page = await context.new_page()
        try:
            url = site.search_url.format(kw=urllib.parse.quote(keyword))
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            # 结果区基本都在首屏之后异步渲染，先给一点时间，再滚一下触发懒加载
            await page.wait_for_timeout(1500)

            body = (await page.inner_text("body"))[:4000]
            if any(marker in body for marker in site.block_markers):
                self.needs_login.add(site.platform)
                return []

            texts = await self._by_selectors(page, site)
            if not texts:
                await page.mouse.wheel(0, 600)
                await page.wait_for_timeout(1200)
                texts = await self._by_selectors(page, site)
            if not texts:
                raw = await page.evaluate(_FALLBACK_JS)
                texts = [t for t in raw if isinstance(t, str)] if isinstance(raw, list) else []
            return texts
        except Exception:  # noqa: BLE001  单站失败不影响其他站
            return []
        finally:
            await page.close()

    async def _by_selectors(self, page, site: SiteSpec) -> list[str]:
        """按站点已知的卡片选择器取文本；一个都取不到返回空列表。"""
        for selector in site.card_selectors:
            try:
                cards = await page.query_selector_all(selector)
            except Exception:  # noqa: BLE001
                continue
            if not cards:
                continue
            texts: list[str] = []
            for card in cards[: site.max_items]:
                try:
                    text = (await card.inner_text()).strip()
                except Exception:  # noqa: BLE001
                    continue
                if text:
                    texts.append(text)
            if texts:
                return texts
        return []
