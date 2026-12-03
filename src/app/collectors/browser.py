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
from collections.abc import Mapping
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
    # 商品详情页的价格选择器。绑了链接时走这条路，比搜索页稳得多。
    detail_price_selectors: tuple[str, ...] = ()
    # 详情页的标题位置（用来核对「绑的是不是这件东西」）
    detail_title_selectors: tuple[str, ...] = (
        'meta[property="og:title"]',
        "title",
        "h1",
    )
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
    # 站点主动拒绝自动化（返回繁忙/风控页）。这类不是「没登录」，登了也白搭，
    # 只能换手动录价，所以要单独报出来，别让用户以为再登一次就能好。
    refuse_markers: tuple[str, ...] = (
        "系统繁忙",
        "拒绝访问",
    )
    # 只是被限流（同一 IP / 同一账号短时间访太多次）。等几分钟就好，
    # 和「拒绝自动化」不是一回事，别让用户以为这家彻底没救。
    # 京东的频控页长这样：跳 ``pc-frequent-pro.pf.jd.com/?reason=403``，
    # 正文「暂时无法展示该商品的信息，请稍后重试」——它同样走这里。
    limit_markers: tuple[str, ...] = (
        "访问频繁",
        "访问过于频繁",
        "操作太频繁",
        "频繁",
        "无法搜索",
        "暂时无法展示",
        "请稍后再试",
        "请稍后重试",
        "频控",
    )
    # 详情页的登录墙比搜索页窄得多：详情页到处是「扫码登录」浮层，
    # 用搜索那套宽 marker 会把正常商品页误判成未登录，所以单独一套。
    detail_block_markers: tuple[str, ...] = (
        "请登录后查看",
        "登录后查看价格",
        "验证码",
        "安全验证",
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
        detail_price_selectors=(
            '[class*="Price--priceText"]',
            '[class*="priceText"]',
            '[class*="highlightPrice"]',
            '[class*="tm-price"]',
            "#J_StrPriceModBox .tm-price",
            "#J_StrPrice",
            '[itemprop="price"]',
            ".tm-price",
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
        detail_price_selectors=(
            ".summary-price .p-price .price",
            ".p-price .price",
            "#jd-price",
            ".J-p-100012043978",  # 京东详情页价格块常见前缀，取不到会自动降级
            '[itemprop="price"]',
            ".price",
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
        detail_price_selectors=(
            '[class*="goods-price"]',
            '[class*="price"]',
            '[itemprop="price"]',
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
        detail_price_selectors=(
            '[class*="price"]',
            '[class*="Price"]',
            '[itemprop="price"]',
        ),
        login_cookies=(
            (".goofish.com", "unb"),
            (".goofish.com", "cookie2"),
        ),
    ),
)


def enabled_sites() -> tuple[SiteSpec, ...]:
    """按 ``settings.enabled_platforms`` 挑出这一轮要跑的站点。

    为什么要过滤：现在只打通淘宝，另外三家（京东限流、拼多多服务端拒绝、
    闲鱼登录墙）每件资产白等一轮，还会把「未登录 / 限流」刷满状态条，
    把真正要看的淘宝结果埋掉。关掉的平台连试都不试。
    """
    enabled = set(settings.enabled_platforms)
    return tuple(site for site in SITES if site.platform in enabled)


def has_price_marker(text: str) -> bool:
    """文本里有没有价格记号（``¥`` / ``￥`` / ``元``）。

    用来把「筛选栏」「导航条」这类不含价格的块剔掉，只留真正的商品卡片。
    """
    return bool(_CURRENCY.search(text) or _YUAN.search(text))


def cookie_marks_login(cookies: list[dict], site: SiteSpec) -> bool:
    """从 context 的全量 cookie 里判断某站是否已登录。

    **必须用全量 cookie + 后缀匹配**，不能 ``context.cookies(url)`` 按父域名查：
    拼多多的 ``PDDAccessToken`` 是 host-only cookie，只挂在 ``mobile.yangkeduo.com``
    上，拿 ``https://yangkeduo.com/`` 去查会一条都查不到，于是把已登录误判成未登录。
    """
    if not site.login_cookies:
        return True
    for cookie in cookies:
        if not cookie.get("value"):
            continue
        host = (cookie.get("domain") or "").lstrip(".")
        for domain, name in site.login_cookies:
            bare = domain.lstrip(".")
            if cookie.get("name") == name and (host == bare or host.endswith(f".{bare}")):
                return True
    return False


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
        # 默认只跑配置里启用的平台（现在只有淘宝）
        self.sites = sites if sites is not None else enabled_sites()
        # 本轮没登录 / 掉登录的站点，回报给上层提示「去登录一次」
        self.needs_login: set[str] = set()
        # 站点主动拒绝自动化（风控页），只能手动录
        self.refused: set[str] = set()
        # 只是被限流（访问频繁），等几分钟还能查
        self.rate_limited: set[str] = set()
        self.logged: set[str] = set()
        # 本轮有几条报价是从「绑定的商品链接」拿到的（区别于搜索）
        self.from_links: int = 0
        self._pw = None
        self._context = None
        self._fatal: str | None = None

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
        return cookie_marks_login(await context.cookies(), site)

    # --- 采集 -------------------------------------------------------------

    async def collect(
        self, keyword: str, links: Mapping[str, str] | None = None
    ) -> list[CollectedQuote]:
        """查一件东西在各平台的价。

        **绑了链接的平台走商品详情页，没绑的才退回搜索页。**

        这是本采集器最关键的一处取舍：搜索页要对关键词做全文检索，风控最狠
        （京东「访问频繁」、淘宝「亲，请登录」、拼多多「系统繁忙」），
        而商品详情页只是打开一个商品的页面，风控宽松得多，且**不需要登录态**。
        """
        context = await self._ensure_context()
        # 全量 cookie 只取一次，多件资产 × 四个站不用反复走浏览器 IPC
        cookies = await context.cookies()
        links = links or {}

        results: list[CollectedQuote] = []

        for site in self.sites:
            # 已经被风控挡过 / 已被限流的站，这一轮里不再试，省下每件资产一次的等待
            if site.platform in self.refused or site.platform in self.rate_limited:
                continue

            url = links.get(site.platform)
            if url:
                # 详情页不需要登录，所以这里不判 cookie——这正是绑链接的价值：
                # 没登录也能查到这一件东西的价。
                price = await self._item_price(context, site, url, keyword)
                if price is not None:
                    results.append(
                        CollectedQuote(
                            merchant=site.platform,
                            price=price,
                            source=f"link:{site.platform}",
                        )
                    )
                    self.from_links += 1
                await asyncio.sleep(settings.browser_site_delay)
                continue

            # 没绑链接 → 只能靠关键词搜索，而搜索必须登录
            if not cookie_marks_login(cookies, site):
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

    async def _item_price(self, context, site: SiteSpec, url: str, keyword: str) -> int | None:
        """打开一条商品详情页，读出它的价格。

        三层取法：站点已知的价格选择器 → ``itemprop`` / ``content`` 属性 →
        页面最靠前的带价文本（详情页主价总在文档开头，推荐位在下面）。
        """
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            await page.wait_for_timeout(1500)

            body = (await page.inner_text("body"))[:4000]
            # 顺序有讲究：先判限流（最常见），再判拒绝，最后才判登录墙
            if any(marker in body for marker in site.limit_markers):
                self.rate_limited.add(site.platform)
                return None
            if any(marker in body for marker in site.refuse_markers):
                self.refused.add(site.platform)
                return None
            if any(marker in body for marker in site.detail_block_markers):
                # 详情页弹登录：确实要求登录才能看价。标成待登录，但不算拒绝
                self.needs_login.add(site.platform)
                return None

            price = await self._price_by_selectors(page, site.detail_price_selectors)
            if price is not None:
                return price

            raw = await page.evaluate(_FALLBACK_JS)
            texts = [t for t in raw if isinstance(t, str)] if isinstance(raw, list) else []
            # 优先取标题含这件东西的块（避开「猜你喜欢」里的别的商品），
            # 一条都没匹配上才退回「前几条非噪声文本」——详情页第一条基本就是主价。
            pool = [t for t in texts if match_keyword(t, keyword)]
            if not pool:
                pool = [t for t in texts if not is_noise(t)]
            for text in pool[:3]:
                cents = parse_price_cents(text)
                if cents is not None:
                    return cents
            return None
        except Exception:  # noqa: BLE001  单站失败不影响其他站
            return None
        finally:
            await page.close()

    async def _price_by_selectors(self, page, selectors: tuple[str, ...]) -> int | None:
        """按价格选择器逐个试，返回第一个解析得出的价格（分）。"""
        for selector in selectors:
            try:
                nodes = await page.query_selector_all(selector)
            except Exception:  # noqa: BLE001
                continue
            for node in nodes[:4]:
                text = ""
                try:
                    text = (await node.inner_text()).strip()
                except Exception:  # noqa: BLE001
                    text = ""
                if not text:
                    # <meta itemprop="price" content="285.00"> 这类，价格在属性里
                    try:
                        text = (await node.get_attribute("content")) or ""
                    except Exception:  # noqa: BLE001
                        text = ""
                cents = parse_price_cents(text)
                if cents is not None:
                    return cents
        return None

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
            if any(marker in body for marker in site.refuse_markers):
                # 站点主动拒绝（风控页）：登录也救不了，只能手动录
                self.refused.add(site.platform)
                return []
            if any(marker in body for marker in site.limit_markers):
                # 只是搜太勤被限流：等几分钟再来，别当成「没救」
                self.rate_limited.add(site.platform)
                return []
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
        """按站点已知的卡片选择器取文本；一个带价的都没取到就返回空列表。

        必须过滤「带价格记号」：闲鱼未加载完时 ``div[class*="item"]`` 会匹配到
        筛选栏（「综合 最近活跃 距离最近」），那玩意被当成卡片会污染整轮判定。
        """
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
                if text and has_price_marker(text):
                    texts.append(text)
            if texts:
                return texts
        return []
