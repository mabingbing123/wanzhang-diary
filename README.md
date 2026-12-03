# 玩账日记 · 游戏资产回收价看板

> 买卡带、买主机的时候花了多少，现在还能卖多少钱，到底是赚了还是亏了——一张表算清楚。

一个**跑在自己电脑上**的游戏资产账本：录入卡带 / 主机的买入成本，汇总老猎人、闪金电玩、海螺、闲鱼等各处的回收报价，自动算出**最高回收价、盈亏金额、收益率**，并按价格新鲜度提醒你该刷新了。

不发布、不上传、不要登录，数据就是你 `data/tracker.db` 一个文件。

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white">
  <img alt="Pydantic" src="https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white">
  <img alt="SQLAlchemy" src="https://img.shields.io/badge/SQLAlchemy-2.0%20async-D71F00?logo=sqlalchemy&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-local-003B57?logo=sqlite&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-green">
  <img alt="Local only" src="https://img.shields.io/badge/%E6%95%B0%E6%8D%AE-%E4%BB%85%E6%9C%AC%E5%9C%B0-brightgreen">
</p>

---

## 为什么做这个

玩家手里的卡带和主机，本质是**一堆会缓慢贬值的资产**。但想知道"我这堆东西现在还能换多少钱"，得挨个打开回收商小程序查一遍，价格还天天变，查完也记不住。

市面上的记账软件记的是"花了多少"，没有一个工具记的是**"现在还能卖多少"**——而后者才是你决定"要不要出掉"的真正依据。

玩账日记把这件事压成一屏：

```
成本 328  →  最高回收 290（闪金电玩）  →  -38.00  /  -11.6%
```

一眼就知道该不该出、出给谁。

---

## 看板长什么样

![玩账日记看板](docs/dashboard.png)

**Y2K 甜酷风**：浅紫网格底 + 荧光粉/青柠/电光蓝撞色，卡片和按钮都是硬边描边 + 实心投影的贴纸感，标题斜切带粉色重影，左上角是 8-bit 像素卡带 logo。

顶部四张汇总卡（总投入 / 最高回收总值 / 总盈亏 / 待刷新），下面一张主表，一行一张卡：成本 → 各商家回收价 → 最高回收 → 盈亏 → 收益率。

- **最高价自动高亮**：玫红数字 + 青柠「最高」徽标，一眼看出该出给谁
- **红赚绿亏**（国内习惯，和股票软件一致）
- **价格新鲜度圆点**：绿 ≤3 天　灰紫 4–14 天　橙 >14 天，鼠标悬停看具体天数
- 点「没变」只刷新时间戳，不用重填数字

> 界面不依赖任何 CDN 或外部字体，断网也能正常显示。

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
│   ├── models/                 # Game / Quote（映射既有表，旧库可直接复用）
│   ├── schemas/                # GameCreate/Out、QuoteCreate/Out、BoardData…
│   ├── repositories/           # GameRepository / QuoteRepository
│   ├── services/               # AssetService / BoardService / CrawlService
│   ├── collectors/             # BaseCollector / CSV 解析 / Playwright 采集
│   ├── api/v1/                 # games · quotes · board · crawl · system
│   ├── web/pages.py            # 看板页面（Jinja2，与 API 共用 service）
│   ├── utils/time_utils.py     # 距今天数 / 时效分级
│   └── templates/index.html    # 看板模板（Y2K）
├── tests/
│   ├── conftest.py             # 临时库 + ASGI 客户端 + service fixtures
│   ├── test_api/               # 接口层（CRUD / 报价 / 看板 / 页面）
│   └── test_services/          # 业务层纯计算
├── data/tracker.db             # 数据库（首次运行自动生成，已 gitignore）
├── Dockerfile / docker-compose.yml / Makefile
├── pyproject.toml              # 依赖 · ruff · pytest 配置
└── .env.example
```

### 数据模型

只有两张表，够用且好扩展：

```sql
games  (id, name, platform, category, cost_price, purchase_date, note, watch, created_at)
quotes (id, game_id, merchant, price, source, quote_date, created_at)
```

`quotes` 存**全量历史报价**（按 `(game_id, merchant)` 取最新一条作为当前价），所以日后加价格曲线不用改表结构。所有金额都是 **`int` 分**，避免浮点误差。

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

# 2. 安装（可编辑模式，含测试工具）
pip install -e ".[dev]"

# 3. 启动
python -m app.main
```

浏览器打开 **http://127.0.0.1:8000**，接口文档在 **http://127.0.0.1:8000/docs**。

> 想要公开页面自动采集，再装可选依赖：
> ```bash
> pip install -e ".[crawl]"
> playwright install chromium
> ```

---

## 开发

```bash
pytest                                  # 21 个用例，覆盖接口 + 业务计算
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
| `GET` | `/api/v1/board` | 看板数据（行、汇总、动态商家列） |
| `GET` | `/api/v1/merchants` | 预置回收商列表 |
| `GET` | `/api/v1/health` | 健康检查（容器探活） |
| `POST` | `/api/v1/games` | 新增资产 |
| `GET` | `/api/v1/games` | 资产列表 |
| `GET` | `/api/v1/games/{id}` | 资产详情 |
| `PATCH` | `/api/v1/games/{id}` | 局部更新（`PUT` 仅为兼容保留） |
| `DELETE` | `/api/v1/games/{id}` | 删除资产（连带删除报价） |
| `POST` | `/api/v1/games/{id}/quotes` | 录入一条回收价 |
| `POST` | `/api/v1/games/{id}/confirm` | 「价格没变」：刷新时间戳 |
| `POST` | `/api/v1/crawl` | 手动触发一轮采集 |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/games \
  -H "Content-Type: application/json" \
  -d '{"name":"塞尔达传说 王国之泪","platform":"NS","cost_price":32800}'

curl -X POST http://127.0.0.1:8000/api/v1/games/1/quotes \
  -H "Content-Type: application/json" \
  -d '{"merchant":"闪金电玩","price":29000}'
```

> 金额单位均为**分**（`32800` = ¥328.00）；`price` 必须大于 0，成本不能为负，日期须为 `YYYY-MM-DD`，否则返回 422。

---

## 三种录价方式

### 1. 手动录价（最常用）

表格每行点「录价」→ 选商家 → 填价格。几秒钟一条。

### 2. CSV 批量导入（首次建账最快）

```csv
game_name,merchant,price_yuan
塞尔达传说 王国之泪,老猎人,285
塞尔达传说 王国之泪,闪金电玩,290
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

### 3. 公开页面采集（可选）

在 `src/app/collectors/public_page.py` 的 `SITE_REGISTRY` 里配好目标站点：

```python
SITE_REGISTRY = [
    SiteConfig(
        merchant="某站",
        search_url="https://example.com/search?q={kw}",
        item_selector=".product-card",
        price_selector=".price",
    ),
]
```

配好后点页面上的「立即采集」，或等每日 9:00 定时任务自动跑。

> ⚠️ 只配**无需登录的公开页面**。采集器内置随机停顿（默认 3–8 秒）、单轮限量，遇到验证码 / 登录墙会自动中止并提示改用手动录入。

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
| `GPT_FRESH_DAYS` / `GPT_STALE_DAYS` | `3` / `14` | 时效阈值（天） |

---

## Docker 部署

```bash
docker compose up -d --build
```

数据库通过 `./data:/app/data` 挂到宿主机，容器重建不丢账。镜像内置 `HEALTHCHECK`，探活打的是 `/api/v1/health`。

---

## 关于「自动获取回收价」，说清楚边界

这是本项目最需要坦白的地方。

**能做到的**：公开网页的低频采集（Playwright），加手动 / CSV 录入。

**做不到的**：老猎人、闪金电玩这类**只存在于小程序里**的报价，没有公开网页，也没有对外接口。抓它们的私有接口属于程序破解，接口有签名加密且随时改版，几天就失效，还可能让你的账号被风控——所以本项目**不做，也不建议做**。

**这条设计是刻意的，不是偷懒**：

- 回收价本身是缓慢浮动的，不是每天跳水，**「3 天内算新鲜」对决策完全够用**
- 所以产品不追求假实时，而是保证**「你永远知道这个价格有多新」**——价格会老，但它诚实
- 真正需要天天盯的只有准备出手的那几张，其余是收藏，没必要陪你焦虑

需要更省力时的替代路径：**截图 OCR 录价**（自己截图 → 识别填入），数据由你主动提供，风险最低（见路线图）。

---

## 合规与使用边界

本项目定位为**个人自用工具**：

- 数据全部留在本地，不发布、不上传、不商用、不转售
- 采集仅限公开可见页面，低频、模拟人工间隔
- 不做接口破解、不绕过验证码 / 登录墙、不高频批量抓取
- 请自行遵守各平台用户协议；因使用方式不当产生的后果由使用者承担

---

## 路线图

- [x] **分层架构重构**：src layout · Pydantic v2 · SQLAlchemy 2.0 async · DI
- [x] **测试覆盖**：接口 + 业务计算 21 个用例
- [x] **容器化**：Dockerfile / docker-compose / healthcheck
- [ ] **价格历史曲线**：`quotes` 已存全量，加个图表页即可
- [ ] **截图 OCR 录价**：拍卡商小程序价格页，识别后填价
- [ ] **导出 / 备份**：整库导出 CSV / Excel
- [ ] **已出售归档**：记录实际成交价，沉淀真实回血数据

---

## License

[MIT](LICENSE) © 2026 mabingbing123
