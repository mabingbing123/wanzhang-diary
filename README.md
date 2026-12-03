# 玩账日记 · 游戏资产回收价看板

> 买卡带、买主机的时候花了多少，现在还能卖多少钱，到底是赚了还是亏了——一张表算清楚。

一个**跑在自己电脑上**的游戏资产账本：录入卡带 / 主机的买入成本，汇总老猎人、闪金电玩、海螺、闲鱼等各处的回收报价，自动算出**最高回收价、盈亏金额、收益率**，并按价格新鲜度提醒你该刷新了。

不发布、不上传、不要登录，数据就是你 `data/tracker.db` 一个文件。

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white">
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

上图示例里 5 件资产：总投入 ¥3793，现在最多能回收 ¥2903，合计亏 ¥890；其中只有「马力欧赛车 世界」是赚的（+¥19 / +4.8%），Switch OLED 亏得最多（−¥579）。

> 界面不依赖任何 CDN 或外部字体，断网也能正常显示。

---

## 核心特性

| 特性 | 说明 |
|---|---|
| **本地优先** | SQLite 单文件，数据只在你电脑上，无账号、无云端、无遥测 |
| **Y2K 甜酷界面** | 浅紫网格 + 荧光撞色 + 硬边投影贴纸感，像素卡带 logo，零 CDN 依赖 |
| **回收价横向对比** | 同一张卡的多个商家报价并排成列，最高价自动高亮 |
| **盈亏即时计算** | 成本 → 最高回收价 → 盈亏额 / 收益率，红赚绿亏 |
| **时效透明** | 每个价格带时间戳与新鲜度分级，超期自动标黄提醒 |
| **零负担刷新** | 「价格没变」一键刷新 / 批量确认，把维护成本压到接近零 |
| **三种录价方式** | 行内手动录、CSV 批量导入、公开页面定时采集 |
| **合规采集** | 仅公开页面、低频、随机停顿，遇验证码/登录墙立即停止 |
| **金额用「分」存储** | 整数存储避免浮点误差，展示时再转元 |

---

## 快速开始

```bash
git clone https://github.com/mabingbing123/wanzhang-diary.git
cd wanzhang-diary
```

```bash
# 1. 虚拟环境
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS / Linux

# 2. 安装
pip install -e .

# 3. 启动
python -m app.main
```

浏览器打开 **http://127.0.0.1:8000** 就能用了。首次启动会自动建库建表。

想要公开页面自动采集，再装可选依赖：

```bash
pip install -e ".[crawl]"
playwright install chromium
```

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
from app.services.collectors.manual import import_csv
result = import_csv("prices.csv")
# → {"imported": 6, "skipped": 0, "errors": []}
```

按**游戏名精确匹配**已有资产，名字对不上的行会跳过并在 `errors` 里列出（不会静默丢数据）。几十张卡一次录完，比逐个点快得多。

### 3. 公开页面采集（可选）

在 `app/services/collectors/public_page.py` 的 `SITE_REGISTRY` 里配好目标站点的选择器：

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

复制 `.env.example` 为 `.env` 后按需修改（项目根目录的 `.env` 会自动加载）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `GPT_HOST` | `127.0.0.1` | 监听地址（改 `0.0.0.0` 可局域网访问） |
| `GPT_PORT` | `8000` | 端口 |
| `GPT_DB_PATH` | `data/tracker.db` | 数据库路径 |
| `GPT_DAILY_HOUR` | `9` | 每日采集小时 |
| `GPT_DAILY_MINUTE` | `0` | 每日采集分钟 |
| `GPT_CRAWL_MIN_DELAY` | `3.0` | 采集最小间隔（秒） |
| `GPT_CRAWL_MAX_DELAY` | `8.0` | 采集最大间隔（秒） |

---

## 项目结构

```
wanzhang-diary/
├── app/
│   ├── main.py                  # FastAPI 入口 · 路由 · 定时任务
│   ├── config.py                # 配置与时效阈值
│   ├── db.py                    # SQLite 建表与连接
│   ├── models.py                # 领域模型（Game / Quote）
│   ├── repositories.py          # 数据访问层
│   ├── services/
│   │   ├── price_service.py     # 看板组装 · 盈亏与时效计算
│   │   ├── crawl_service.py     # 采集编排（游标式，单条失败不影响整体）
│   │   └── collectors/
│   │       ├── base.py          # 采集器抽象基类
│   │       ├── manual.py        # 手动 / CSV 导入
│   │       └── public_page.py   # Playwright 公开页面采集
│   └── templates/index.html     # 看板页面（原生 HTML+JS，无前端构建）
├── data/tracker.db              # 数据库（首次运行自动生成，已 gitignore）
├── pyproject.toml
└── README.md
```

**数据模型**只有两张表，够用且好扩展：

```sql
games  (id, name, platform, category, cost_price, purchase_date, note, watch, created_at)
quotes (id, game_id, merchant, price, source, quote_date, created_at)
```

`quotes` 存**全量历史报价**，所以日后加价格曲线不用改表结构。

---

## API

看板本身是服务端渲染的，同时开放 JSON 接口，方便你自己写脚本或接快捷指令：

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/board` | 完整看板数据（含汇总、每行报价、盈亏、时效） |
| `GET` | `/api/merchants` | 预置商家列表 |
| `POST` | `/api/games` | 新增资产 |
| `PUT` | `/api/games/{id}` | 修改资产 |
| `DELETE` | `/api/games/{id}` | 删除资产 |
| `POST` | `/api/games/{id}/quotes` | 录入一条报价 |
| `POST` | `/api/games/{id}/confirm` | 「价格没变」刷新时效 |
| `POST` | `/api/crawl` | 手动触发一轮采集 |

```bash
curl -X POST http://127.0.0.1:8000/api/games \
  -H "Content-Type: application/json" \
  -d '{"name":"塞尔达传说 王国之泪","platform":"NS","cost_price":32800,"watch":1}'

curl -X POST http://127.0.0.1:8000/api/games/1/quotes \
  -H "Content-Type: application/json" \
  -d '{"merchant":"闪金电玩","price":29000}'
```

> 金额单位均为**分**（`32800` = ¥328.00）。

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

- [ ] **价格历史曲线**：`quotes` 已存全量，加个图表页即可
- [ ] **截图 OCR 录价**：拍卡商小程序价格页，识别后填价，大幅减少手动量
- [ ] **导出 / 备份**：整库导出 CSV / Excel
- [ ] **已出售归档**：记录实际成交价，沉淀真实回血数据
- [ ] **多货币 / 多账本**：区分主力机收藏与待出手

---

## License

[MIT](LICENSE) © 2026 mabingbing123
