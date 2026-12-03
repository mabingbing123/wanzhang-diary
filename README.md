# 玩账日记 · 游戏资产回收价看板

> 买卡带、买主机的时候花了多少，现在还能卖多少钱，到底是赚了还是亏了——一张表算清楚。

一个**跑在自己电脑上**的游戏资产账本：录入卡带 / 主机的买入成本，汇总电商平台的行情价，自动算出**平台均价、最低价、盈亏金额、收益率**，并按价格新鲜度提醒你该刷新了。**每次打开页面都会自动跑一轮行情查询**（`POST /api/v1/board/refresh`），盈亏统一按**各平台最低价**算——按最低能成的价估，才不会高估手里这批货。

> **当前只开通淘宝**。京东、拼多多、闲鱼三家不是没写，是每件资产都在白等一轮：京东限流、拼多多服务端拒绝、闲鱼会话反复失效（实测结论见「自动查价」一节的验证记录）。先把淘宝这条链路跑顺，其余三家用 `GPT_ENABLED_PLATFORMS` 一个开关随时加回来，代码和站点配置都还在。

买完回来懒得一条条敲？**把订单截图丢进来，本地 OCR 认名字和价格**，勾选确认就入库。图片本身不出本机；只有被截断的**游戏名**会拿去公开资料库查完整写法，这个动作可以一键关掉。

不发布、不上传、不要登录，数据就是你 `data/tracker.db` 一个文件。

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white">
  <img alt="Pydantic" src="https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white">
  <img alt="SQLAlchemy" src="https://img.shields.io/badge/SQLAlchemy-2.0%20async-D71F00?logo=sqlalchemy&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-local-003B57?logo=sqlite&logoColor=white">
  <img alt="OCR" src="https://img.shields.io/badge/OCR-RapidOCR%20(offline)-FF6F00">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-green">
  <img alt="Local only" src="https://img.shields.io/badge/%E6%95%B0%E6%8D%AE-%E4%BB%85%E6%9C%AC%E5%9C%B0-brightgreen">
</p>

---

## 为什么做这个

玩家手里的卡带和主机，本质是**一堆会缓慢贬值的资产**。但想知道"我这堆东西现在还能换多少钱"，得挨个打开回收商小程序查一遍，价格还天天变，查完也记不住。

市面上的记账软件记的是"花了多少"，没有一个工具记的是**"现在还能卖多少"**——而后者才是你决定"要不要出掉"的真正依据。

玩账日记把这件事压成一屏：

```
成本 328  →  淘宝 300 / 京东 310 / 闲鱼 320  →  均价 310、最低 300  →  -28.00  /  -8.5%
```

一眼就知道该不该出、在哪个平台出最划算。盈亏按**最低**那个价算，是"现在立刻出手能拿回多少"的保守估计。

---

## 看板长什么样

![玩账日记看板](docs/dashboard.png)

**Y2K 甜酷风**：浅紫网格底 + 荧光粉/青柠/电光蓝撞色，卡片和按钮都是硬边描边 + 实心投影的贴纸感，标题斜切带粉色重影，左上角是 8-bit 像素卡带 logo。

顶部四张汇总卡（总投入 / 最低价总值 / 总盈亏 / 待刷新），下面一张主表，一行一张卡：成本 → 各平台均价 → 均价 → 最低价 → 盈亏 → 收益率。

- **打开页面自动查一轮**：前端每次加载都会打一次 `/board/refresh`，顶部状态条如实告诉你"跑了没有、为什么没跑、取到几条"；10 分钟内重复打开不会重复打站点（冷却，可配），手动点「立即查价」可插队
- **盈亏按最低价算**：`最低价 − 成本`。均价只作行情参考，摆在同一行右侧
- **只看电商行情**：表格里的平台列由 `GPT_ENABLED_PLATFORMS` 决定（默认只有淘宝），老猎人、闪金电玩这类第三方回收商的报价不进表（记录仍留在库里，把名字加进这个数组就能恢复展示）
- **同平台多家店取平均**：「淘宝-A 店」「淘宝-B 店」会合并成淘宝一格的均价
- **均价最高自动高亮**：玫红数字 + 青柠「最优」徽标，一眼看出在哪个平台出最划算；最低价那格是蓝色数字 + 平台名徽标
- **盈亏只对有报价的资产算**：没录价的不会把收益率拖成 -80% 这种失真数字，卡上会标「3/7 件有报价」
- **红赚绿亏**（国内习惯，和股票软件一致）
- **价格新鲜度圆点**：绿 ≤3 天　灰紫 4–14 天　橙 >14 天，鼠标悬停看具体天数
- 点「没变」只刷新时间戳，不用重填数字

> 界面不依赖任何 CDN 或外部字体，断网也能正常显示。

---

## 图片导入：截图直接变资产

![图片导入](docs/import.png)

点右上角「📷 图片导入」，把**订单截图**丢进去（选文件 / 拖进来 / `Ctrl+V` 粘贴都行），几秒后得到一张可编辑的确认表：

- 认出的游戏名、平台、类型、价格都是**可编辑的控件**，认错了直接改
- 名称下方常驻一行小徽标：`NS` `卡带` —— **平台和类型永远写明**，不用点开下拉去猜
- 不是游戏 / 主机的（虚拟点卡、收纳包、会员卡券）默认**不勾选**，并写明原因
- 库里已有同名资产会标出来，避免建两条一样的账
- 勾哪几条就导哪几条，一行「导入 3 项」入库

识别和名称清洗都是**本地跑的**（RapidOCR + onnxruntime），图片不出本机，也不需要任何 API Key。

### 名字太长被截断怎么办

二手平台会把标题砍成 `任天堂Switch游戏卡带NS 塞尔...`，剥完噪声只剩「塞尔」两个字。这里分两步解决：

**第一步，本地规则清洗**（零延迟、零网络）：

1. 摘掉尾部省略号（`...`、`…`，以及 OCR 常把它认成的 `.V`）
2. 认平台：`NS` / `NS2` / `PS5` / `PS4` / `PSV` / `XBOX` / `PC`，单独成字段
3. 循环剥掉品牌（任天堂、Nintendo）、品类（游戏卡带、光盘）、成色（二手、全新未拆）、版本（港版、首发）、语言（简体中文）、营销词（包邮）——前缀和后缀都剥
4. 名字短到只剩两三个字时，查内置的**常见游戏别名表**补成通行译名

**第二步，联网补全**（默认自动执行，界面不提供开关）：拿清洗后的名字去公开资料库查完整写法

| 数据源 | 覆盖 | 说明 |
|---|---|---|
| 萌娘百科 `api.php?action=opensearch` | 主机 / ACG 游戏 | 中文名最全，大陆可直连 |
| Steam `api/storesearch` | PC / 多平台 | 补官方中文名 |
| VNDB `kana/vn` | 视觉小说 / galgame | 「月姬」这类只有它查得到 |

几条刻意的克制：

- **只发名字，不发图片，不发账号**；一个名字最多 3 个请求、单个 3.5 秒超时、并发上限 3
- 结果按 30 天写进本地 `title_lookup` 表，同一张图重导不会再查一遍
- **不硬猜**：查到多个「塞尔达传说 xxx」时不替你挑具体作，只列成候选让你点；查询词本身已是完整条目名（「月姬」）时绝不覆盖
- 查不到就保持原名，**补全失败绝不会变成导入失败**

实测同一张闲鱼订单截图的效果：

| OCR 原文 | 清洗后 | 类型 | 补全 |
|---|---|---|---|
| `任天堂Switch游戏卡带NS塞尔.V` | 塞尔达传说 | NS · 卡带 | 候选：王国之泪 / 旷野之息 / 织梦岛… |
| `任天堂Switch游戏卡带NS三位..` | **三位一体** | NS · 卡带 | 本地别名表直接补全 |
| `任天堂Switch游戏卡带NS人类..V` | **人类一败涂地** | NS · 卡带 | 萌娘百科核对一致 |
| `任天堂Switch游戏卡带NS深夜V` | **深夜廻** | NS · 卡带 | 本地别名表直接补全 |
| `任天堂Switch游戏NS月姬表线.` | **月姬表线** | NS · 卡带 | 名字够长，不被别名压短 |

> 需要完全离线时：接口加 `?online=false`，或设 `GPT_LOOKUP_ENABLED=false`，此时只走本地清洗 + 别名表。

### 它是怎么把「标题」和「价格」对上的

不去做复杂的版面分析，而是利用购物列表的固定结构——**价格永远在最右边**：

1. 找出所有 `¥248.00` 这类价格，当作**锚点**（顺手兼容 OCR 把 `00` 认成 `db` 的情况）
2. 取锚点左侧、垂直方向紧邻、左边界对齐的文本行，拼成标题
3. 标题被 `…` 截断时会压到价格上，所以判断用**左边界**而不是右边界
4. 按关键词归类：主机 / 数码设备 / 卡带 / 虚拟商品 / 周边配件

实测一张闲鱼「买到的宝贝」截图（4 条商品）能全部正确还原：

| 截图原文 | 识别结果 |
|---|---|
| 基本全新 红色沙漠ps5 港版首发 / Day One Edit　`¥248.db` | 红色沙漠　PS5　**248.00** |
| 全新未拆封：Switch 动物迷城 / Back to the　`¥358.00` | 动物迷城　NS　**358.00** |
| 索尼PS5 Portal串流掌机港版 / +DOBE硬壳收纳包无　`¥1150.00` | 索尼 Portal 串流掌机　主机　**1150.00** |
| 百度网盘Svip日卡 支持极速下载倍　`¥3.28` | ⛔ 虚拟商品，默认不导入 |

### 为什么不直接「全自动入库」

OCR 一定会有认错的时候——把价格认错、把配件当游戏。**记错账比手动录慢得多**。所以流程刻意做成「识别 → 人工确认 → 入库」两步，改两个字的成本，远低于事后发现账面不对再翻订单的成本。

> 依赖装不上 / 想关掉这个功能：`pip install -e ".[ocr]"` 安装，或设 `GPT_OCR_ENABLED=false`。接口会返回 503 并提示怎么修，不会静默失败。

---

## 架构

分层很严格，依赖方向**永远单向**，不允许回头：

```
api  ──►  services  ──►  repositories  ──►  models (SQLAlchemy)
 │            │                │
 │            └──► collectors  └──► db/session
 └──► schemas (Pydantic v2)          ▲
                                     │
                              dependencies (DI 组装)
```

| 层 | 目录 | 职责 | 明确不做的事 |
|---|---|---|---|
| **API** | `api/v1/` | 解析请求、校验入参、调 service、返回响应 | 不写 SQL，不含业务判断 |
| **Service** | `services/` | 业务规则、事务边界（一次操作 = 一个原子提交） | 不碰 HTTP，不写 SQL |
| **Repository** | `repositories/` | 纯数据访问，只 `flush` 不 `commit` | 不含业务规则 |
| **Model** | `models/` | ORM 映射 | 不含查询逻辑 |
| **Schema** | `schemas/` | Pydantic v2 请求/响应契约 | 不含业务逻辑 |
| **Collector** | `collectors/` | 只负责「拿到报价」 | 不写库（落库交给 service） |
| **DI** | `dependencies.py` | 组装 session / repository / service | 不含业务 |

几个刻意的设计决定：

- **异常不跨层泄漏**：service 抛 `NotFoundError`，由 `main.py` 的异常处理器翻译成 404，所以 service 可以脱离 FastAPI 单测。
- **事务边界在 service**：repository 只 `flush()`，service 决定何时 `commit()`，保证"删资产 + 删报价"是一个原子操作。
- **异步全链路**：`AsyncSession` + `aiosqlite`，看板用「一次查全量最新报价 + 内存聚合」而不是 N+1。
- **取最新报价用 `MAX(id)` 而非 `MAX(created_at)`**：同一天录入多条时时间戳可能完全相同，用自增主键才不会漏或重。

### 目录结构

```
wanzhang-diary/
├── src/app/
│   ├── main.py                 # 应用工厂 · lifespan · 定时任务 · 异常处理
│   ├── config.py               # pydantic-settings（GPT_ 前缀环境变量）
│   ├── dependencies.py         # DI：session / repository / service
│   ├── exceptions.py           # DomainError / NotFoundError / ValidationError
│   ├── db/
│   │   ├── base.py             # DeclarativeBase
│   │   └── session.py          # async engine · sessionmaker · init_db
│   ├── models/                 # Game / Quote / TitleLookup（旧库可直接复用）
│   ├── schemas/                # GameCreate/Out、QuoteCreate/Out、BoardData…
│   ├── repositories/           # GameRepository / QuoteRepository / LookupRepository
│   ├── services/               # AssetService / BoardService / CrawlService / ImportService / TitleResolver
│   ├── recognizers/            # 截图识别：OCR 引擎抽象 + 标题/价格解析 + 名称清洗 + 别名表
│   ├── collectors/             # browser（登录态真浏览器）/ public_page（匿名兜底）/ CSV 解析
│   ├── api/v1/                 # games · quotes · board · crawl · imports · system
│   ├── web/pages.py            # 看板页面（Jinja2，与 API 共用 service）
│   ├── utils/time_utils.py     # 距今天数 / 时效分级
│   └── templates/index.html    # 看板模板（Y2K）
├── tests/
│   ├── conftest.py             # 临时库 + ASGI 客户端 + service fixtures
│   ├── test_api/               # 接口层（CRUD / 报价 / 看板 / 图片导入 / 页面）
│   └── test_services/          # 业务层纯计算 · 截图解析 · 名称清洗 · 联网补全
├── scripts/
│   ├── browser_login.py        # 登录采集：弹窗口让你扫码，登录态存 data/browser-profile
│   └── probe_platform.py       # 查价诊断：登录态 / 取到几条卡片 / 判定成多少价 / --net 看接口返回
├── 采集登录.bat                 # 双击跑 browser_login.py
├── data/tracker.db             # 数据库（首次运行自动生成，已 gitignore）
├── Dockerfile / docker-compose.yml / Makefile
├── pyproject.toml              # 依赖 · ruff · pytest 配置
└── .env.example
```

### 数据模型

三张表，够用且好扩展：

```sql
games        (id, name, platform, category, cost_price, purchase_date, note, watch, created_at)
quotes       (id, game_id, merchant, price, source, quote_date, created_at)
title_lookup (keyword, best, candidates, source, updated_at)   -- 名称补全缓存
```

`quotes` 存**全量历史报价**（按 `(game_id, merchant)` 取最新一条作为当前价），所以日后加价格曲线不用改表结构。`title_lookup` 只是一层查询缓存，删掉不影响任何账目。所有金额都是 **`int` 分**，避免浮点误差。

---

## 快速开始

```bash
git clone https://github.com/mabingbing123/wanzhang-diary.git
cd wanzhang-diary
```

```bash
# 1. 虚拟环境
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux

# 2. 安装（可编辑模式，含测试工具 + 截图识别）
pip install -e ".[dev,ocr]"

# 3. 启动
python -m app.main
```

浏览器打开 **http://127.0.0.1:8000**，接口文档在 **http://127.0.0.1:8000/docs**。

> **Windows 日常使用**：装好之后直接双击根目录的 `启动.bat` 就行——它会切到项目目录、起服务、5 秒后自动打开浏览器。
> 改过 Python 代码必须重启服务才生效（模板改动刷新页面即可）。

> 想让「打开页面就查一轮启用平台的价」真正取到数，再装浏览器依赖：
> ```bash
> pip install -e ".[crawl]"
> playwright install chromium
> ```
> 然后双击 **`采集登录.bat`**，在弹出的窗口里把淘宝 / 京东 / 拼多多 / 闲鱼各扫一次码。

---

## 开发

```bash
pytest                                  # 140 个用例，覆盖接口 + 业务计算 + 截图解析 + 名称清洗/补全
ruff check . && ruff format --check .
ruff check --fix . && ruff format .     # 自动修
```

有 `make` 的环境可以直接：

```bash
make install    # 建虚拟环境 + 装依赖
make check      # lint + test
make run        # 启动
```

测试关键点：`tests/conftest.py` 在 import 应用**之前**把 `GPT_DB_PATH` 指向临时目录（`settings` 是模块级单例，只在首次 import 读环境变量），每个用例前后重建表，用例之间互不影响。

---

## API

主入口 `/api/v1`，同时兼容 v0.1 的 `/api/*` 旧路径（不进文档，避免重复）。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/board` | 看板数据（行、汇总、平台列、最近查价时间） |
| `POST` | `/api/v1/board/refresh` | 查一轮启用平台的行情（页面每次打开自动调用，`?force=true` 跳过冷却） |
| `GET` | `/api/v1/merchants` | 录价下拉的平台选项（= `GPT_ENABLED_PLATFORMS`） |
| `GET` | `/api/v1/health` | 健康检查（容器探活） |
| `POST` | `/api/v1/games` | 新增资产 |
| `GET` | `/api/v1/games` | 资产列表 |
| `GET` | `/api/v1/games/{id}` | 资产详情 |
| `PATCH` | `/api/v1/games/{id}` | 局部更新（`PUT` 仅为兼容保留） |
| `DELETE` | `/api/v1/games/{id}` | 删除资产（连带删除报价） |
| `POST` | `/api/v1/games/{id}/quotes` | 录入一条平台报价 |
| `POST` | `/api/v1/games/{id}/confirm` | 「价格没变」：刷新时间戳 |
| `POST` | `/api/v1/crawl` | 手动触发一轮采集 |
| `POST` | `/api/v1/board/refresh` | 查一轮启用平台的行情（页面每次打开自动打，带冷却与单飞） |
| `POST` | `/api/v1/board/browser-login` | 弹出登录采集窗口（本机 GUI，扫码登录启用平台） |
| `POST` | `/api/v1/imports/analyze` | 上传截图，返回识别候选（**不入库**），`?online=false` 可离线 |
| `POST` | `/api/v1/imports/resolve` | 补全单个游戏名（返回最佳建议 + 候选） |
| `POST` | `/api/v1/imports/confirm` | 确认导入识别结果 |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/games \
  -H "Content-Type: application/json" \
  -d '{"name":"塞尔达传说 王国之泪","platform":"NS","cost_price":32800}'

curl -X POST http://127.0.0.1:8000/api/v1/games/1/quotes \
  -H "Content-Type: application/json" \
  -d '{"merchant":"淘宝","price":30000}'

# 截图识别（返回候选，不入库）
curl -X POST http://127.0.0.1:8000/api/v1/imports/analyze -F "file=@order.jpg"

# 只想补一个名字（比如手动改了名字后重新查）
curl -X POST http://127.0.0.1:8000/api/v1/imports/resolve \
  -H "Content-Type: application/json" \
  -d '{"name":"黑神话","force":true}'
# → {"name":"黑神话：悟空","candidates":[...],"source":"moegirl","filled":true}
```

> 金额单位均为**分**（`32800` = ¥328.00）；`price` 必须大于 0，成本不能为负，日期须为 `YYYY-MM-DD`，否则返回 422。

---

## 三种录价方式

### 1. 手动录价（最常用）

表格每行点「录价」→ 选平台（淘宝 / 京东 / 拼多多 / 闲鱼）→ 填价格。几秒钟一条。
同一平台想区分店铺就直接写「淘宝-A 店」，看板会自动并到淘宝那一格取平均。

### 2. CSV 批量导入（首次建账最快）

```csv
game_name,merchant,price_yuan
塞尔达传说 王国之泪,淘宝,300
塞尔达传说 王国之泪,京东,310
PS5 DualSense 手柄,闲鱼,360
```

```python
import asyncio

from app.db.session import get_sessionmaker
from app.repositories import GameRepository, QuoteRepository
from app.services import AssetService


async def main() -> None:
    async with get_sessionmaker()() as session:
        service = AssetService(session, GameRepository(session), QuoteRepository(session))
        print(await service.import_quotes_csv("prices.csv"))
        # → {"imported": 3, "skipped": 0, "errors": []}


asyncio.run(main())
```

按**游戏名精确匹配**已有资产，名字对不上的行会跳过并在 `errors` 里列出（不会静默丢数据）。

### 3. 自动查价：用你自己的登录态（推荐路径）

四家平台的搜索页**在未登录时一律拿不到结果**（淘宝「亲，请登录」、京东跳登录页、拼多多跳登录页、闲鱼直接「非法访问」）。这是实测结论，不是猜测。

所以本项目走的是「**借用你自己的登录态**」，而不是破解站点的风控签名：

1. 双击根目录 **`采集登录.bat`**，或点看板右上角的「🔑 登录采集」；
2. 在弹出的 Chromium 窗口里把四个平台各登录一次（扫码就行，只登一两个也可以）；
3. 回命令行按回车，脚本会检查各站登录 cookie 并打印结果。

登录态存在 `data/browser-profile/`（已 gitignore，不会进仓库、不会上传）。之后每次打开看板：

```
拉起浏览器 → 复用这份登录态 → 打开搜索页 → 读首屏商品卡片的价格 → 取最低价入库
```

几个刻意守住的边界：

- **不破解签名**：`anti_content` / `sign` / `_m_h5_tk` 这类风控参数由页面自己的 JS 算，程序只读页面上**已经渲染出来**的价格；
- **不并发轰炸**：一次只开一个搜索页，站点间间隔默认 1.2 秒，单轮最多 10 件；
- **遇阻即停**：出现验证码 / 登录墙，该站立即放弃并把平台名回报到页面顶部，让你去补登录，绝不尝试绕过；
- **登录态过期是常态**（一般几周），过期后状态条会点名「拼多多 / 闲鱼 还没登录」，重跑一次 `采集登录.bat` 即可。

> **查不到价时怎么定位**：跑一次诊断脚本，它会逐站告诉你「登录态有没有 / 取到几条卡片文本 / 判定成多少价」——
> ```bash
> .venv\Scripts\python.exe scripts\probe_platform.py "塞尔达传说 王国之泪"
> ```
> 输出里若「取到 0 条」，说明站点改版了选择器，把输出发我，我按真实结构调 `collectors/browser.py` 里的 `SITES`。
>
> 加 `--net` 还能看到**页面自己发出的接口响应**（只记录、不伪造请求）：
> 「接口里有价格、DOM 抓不到」是选择器问题，能修；「接口一条价格都没有」是服务端不给，修不了。

> ⚠️ **各平台实测结论（2026-12-03，扫码后逐站带 `--net` 验过）**：
>
> | 平台 | 情况 | 怎么办 |
> |---|---|---|
> | 淘宝 | `cookie2` 在，但页面文字仍是「亲，请登录」，28 条 JSON 无一含价格 | 重扫一次，登完在同一个窗口打开 `s.taobao.com` 看到昵称再回车 |
> | 京东 | `pin` / `thor` 有效（确实登上了），但页面回「抱歉由于访问频繁导致无法搜索」，20 条 JSON 无价格 | 这是**临时限流**，等 10~20 分钟再查 |
> | 闲鱼 | `unb` 在，但搜索接口 `mtop.taobao.idlemtopsearch.pc.search` 只回 155 字节，页面在拉 `passport.goofish.com/mini_login` 二维码 | 会话失效，重扫；此时抓到的是推荐流，程序不会拿它当价 |
> | 拼多多 | 登录态有效，8 条 JSON 无一含价格 | 服务端拒绝，选择器修不了；要绕过就得解 `anti_content` 签名——本项目不做，手动录 |
>
> 看板状态条把四种情况分开说：**未登录** / **仅限流（等几分钟）** / **拒绝自动化（只能手动）** / **本轮没匹配到**，不会混成一句「没取到价」。
>
> 一条经验：**cookie 在 ≠ 会话有效**。淘宝和闲鱼都可能带着旧 cookie 打开页面却仍是访客态，所以要信页面文字，别只信 cookie。

**备用采集器**：`collectors/public_page.py` 里还有个匿名版（`SITE_REGISTRY`，默认空表），只适合结构简单、无需登录的公开页面；四家电商用它基本是空转。关掉浏览器采集（`GPT_BROWSER_COLLECT=false`）时才会退回它。

---

## 平台开关：现在只开淘宝

平台的「采集 / 绑链接 / 看板成列 / 录价下拉」全部由**一个配置项**控制，默认只有一个平台：

```bash
# .env（改完重启服务生效）
GPT_ENABLED_PLATFORMS=["淘宝"]
```

关掉一个平台会发生什么：

| 动作 | 行为 |
|---|---|
| 采集 | 该站**连试都不试**，不再为它白等一轮、也不再往状态条上刷「未登录 / 限流」 |
| 绑链接 | 粘该平台的商品链接会**当场被拒**，提示「这个平台现在是关闭的」——不会存进库里却永远采不到价 |
| 看板 | 该平台**不成列**；库里已有的历史报价**不删**，只是不展示 |
| 录价下拉 | 不会出现已关闭的平台 |

想加回来（比如淘宝跑顺了要开京东）：

```bash
GPT_ENABLED_PLATFORMS=["淘宝","京东"]   # 顺序 = 表格里列的顺序
```

站点选择器、登录判定、限流识别这些代码一直都留着（`collectors/browser.py` 的 `SITES`），不用改一行 Python。

---

## 配置

复制 `.env.example` 为 `.env`（项目根的 `.env` 会自动加载），或用同名环境变量覆盖：

| 变量 | 默认 | 说明 |
|---|---|---|
| `GPT_HOST` | `127.0.0.1` | 监听地址（改 `0.0.0.0` 可局域网访问） |
| `GPT_PORT` | `8000` | 端口 |
| `GPT_DB_PATH` | `data/tracker.db` | 数据库路径 |
| `GPT_DEBUG` | `false` | 开启后 SQL 会打印出来 |
| `GPT_ENABLE_SCHEDULER` | `true` | 是否启用每日定时采集 |
| `GPT_DAILY_HOUR` / `GPT_DAILY_MINUTE` | `9` / `0` | 每日采集时间 |
| `GPT_CRAWL_MIN_DELAY` / `GPT_CRAWL_MAX_DELAY` | `3.0` / `8.0` | 采集间隔（秒） |
| `GPT_BROWSER_COLLECT` | `true` | 用 `data/browser-profile` 里的登录态查价；`false` = 退回匿名采集器 |
| `GPT_BROWSER_HEADLESS` | `false` | 无头运行；无头更容易被判成机器人，出问题先看窗口里发生了什么 |
| `GPT_BROWSER_MAX_GAMES` | `10` | 单轮最多查几件资产（启用平台数 × N） |
| `GPT_BROWSER_SITE_DELAY` | `1.2` | 同一件资产在各站点之间的间隔（秒） |
| `GPT_FRESH_DAYS` / `GPT_STALE_DAYS` | `3` / `14` | 时效阈值（天） |
| `GPT_REFRESH_ON_OPEN` | `true` | 打开看板时自动查一轮行情；`false` = 只能手动点「立即查价」 |
| `GPT_REFRESH_COOLDOWN_SEC` | `600` | 两轮之间最小间隔（秒），0 = 不限制（F5 连点会真的去查） |
| `GPT_ENABLED_PLATFORMS` | `["淘宝"]` | **平台总开关**（JSON 数组）：管采集、绑链接、看板列、录价下拉；关掉不删历史报价 |
| `GPT_OCR_ENABLED` | `true` | 是否启用截图识别 |
| `GPT_OCR_MIN_SCORE` | `0.5` | 识别置信度下限 |
| `GPT_OCR_MAX_SIDE` | `2000` | 识别前缩小到该长边（越大越准越慢） |
| `GPT_OCR_MAX_UPLOAD_MB` | `12` | 上传图片大小上限 |
| `GPT_LOOKUP_ENABLED` | `true` | 名称联网补全总开关（`false` = 完全离线，只走本地别名表） |
| `GPT_LOOKUP_TIMEOUT` | `3.5` | 单个补全数据源超时（秒） |
| `GPT_LOOKUP_CONCURRENCY` | `3` | 同时补全几条（别把公开资料库打疼） |

---

## Docker 部署

```bash
docker compose up -d --build
```

数据库通过 `./data:/app/data` 挂到宿主机，容器重建不丢账。镜像内置 `HEALTHCHECK`，探活打的是 `/api/v1/health`。

---

## 关于「自动获取回收价」，说清楚边界

这是本项目最需要坦白的地方。

**能做到的**：用**你自己的登录态**开真浏览器读搜索页上已经渲染的价格（不用你每次手点），加手动 / CSV / 截图录入。

**做不到的**：老猎人、闪金电玩这类**只存在于小程序里**的报价，没有公开网页，也没有对外接口。抓它们的私有接口属于程序破解，接口有签名加密且随时改版，几天就失效，还可能让你的账号被风控——所以本项目**不做，也不建议做**。

**也不会做的**：逆向拼多多 `anti_content`、淘宝 `sign`、京东 `h5st` 这类风控签名。那类脚本要挂着你账号的 token 跑、几周就失效、封号风险最高，收益却只是「省一次登录」。用现成浏览器 + 你已有的登录态，效果一样，风险低一个量级。

**这条设计是刻意的，不是偷懒**：

- 回收价本身是缓慢浮动的，不是每天跳水，**「3 天内算新鲜」对决策完全够用**
- 所以产品不追求假实时，而是保证**「你永远知道这个价格有多新」**——价格会老，但它诚实
- 真正需要天天盯的只有准备出手的那几张，其余是收藏，没必要陪你焦虑

需要更省力时的替代路径：**截图 OCR 录价**（自己截图 → 本地识别 → 确认入库），数据由你主动提供，风险最低——这个功能已经做好了，见上文。

---

## 合规与使用边界

本项目定位为**个人自用工具**：

- 账目数据全部留在本地，不发布、不上传、不商用、不转售
- 查价只在**你自己登录的浏览器会话**里读页面上已渲染的价格，不改签名、不伪造请求、不碰账号密码
- 低频：站点间间隔 1.2 秒、单轮最多 10 件、打开看板触发且 10 分钟冷却
- 名称补全只调**公开、免登录、免 Key 的只读接口**（萌娘百科 / Steam / VNDB 的搜索接口），只发游戏名、不发图片、不发账号，单名字最多 3 次请求、有超时和并发上限，结果本地缓存 30 天
- 不做接口破解、不绕过验证码 / 登录墙、不高频批量抓取
- 请自行遵守各平台用户协议；因使用方式不当产生的后果由使用者承担

---

## 路线图

- [x] **分层架构重构**：src layout · Pydantic v2 · SQLAlchemy 2.0 async · DI
- [x] **测试覆盖**：接口 + 业务计算 + 截图解析 + 名称清洗/补全 140 个用例
- [x] **容器化**：Dockerfile / docker-compose / healthcheck
- [x] **真浏览器查价**：复用你自己的登录态读电商搜索页 / 商品详情页，不破解风控签名
- [x] **截图导入**：本地 OCR 认游戏名与成本价，人工确认后批量入库
- [x] **名称规范化 + 联网补全**：识别平台/类型，把被截断的游戏名补成完整译名（可离线）
- [ ] **价格历史曲线**：`quotes` 已存全量，加个图表页即可
- [ ] **截图录回收价**：同一套 OCR 复用到「卡商报价页」，一次录多家
- [ ] **导出 / 备份**：整库导出 CSV / Excel
- [ ] **已出售归档**：记录实际成交价，沉淀真实回血数据

---

## 更新日志

每次改动都记在 [CHANGELOG.md](CHANGELOG.md) 里：改了什么、为什么改、影响哪个文件。当前 **v0.4.0**。

---

## License

[MIT](LICENSE) © 2026 mabingbing123
