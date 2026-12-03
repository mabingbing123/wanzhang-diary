# 更新日志

本项目的所有重要变更都会记在这里。
格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.4.0] - 2026-12-03

### 新增

- **名称联网补全**：截图标题被 App 用省略号砍断时（`任天堂Switch游戏卡带NS 塞尔...`），
  自动去公开资料库查完整名。数据源按顺序尝试：
  | 来源 | 用途 |
  |---|---|
  | 萌娘百科 opensearch | 主机 / ACG 游戏，中文名最全 |
  | Steam storesearch | PC / 多平台 |
  | VNDB | galgame（如「月姬」） |
- **`title_lookup` 缓存表**：补全结果落库缓存 30 天，同样的名字只查一次
- **`POST /api/v1/imports/resolve`**：单条名称重新联网查，改了名字不用重识整张图
- **`?online=false`**：`/imports/analyze` 支持完全离线模式，只走本地规则

### 改进

- **名称清洗**（`recognizers/title_cleaner.py`）：循环剥离品牌 / 品类 / 平台 / 成色 / 版本 / 营销词，
  前后缀都剥；识别 `NS / NS2 / PS5 / PS4 / PSV / XBOX / PC`
- **别名表**（`recognizers/game_aliases.py`）：约 90 条常见实体游戏的「短名 → 通行译名」，
  只做精确匹配，避免把「月姬表线」压成「月姬」
- **识别结果一定写明平台与类型**：每行常驻 `NS` `卡带` 徽标，识别不出标红「未识别平台」
- **前端**：补全状态说明、候选一键切换下拉、单条重查按钮、联网开关

### 修复

- 名称补全并发时共用同一个 `AsyncSession` 导致全部被跳过 —— 缓存读写加锁串行，HTTP 部分仍并发
- 系列名被硬猜成具体作（拿「塞尔达传说」去查返回「王国之泪」）—— 改为只给候选，不替你选
- 查询词本身已是完整条目（「月姬」）时被覆盖 —— 精确命中不再替换

### 测试

- 36 → 77 个用例

---

## [0.3.0] - 2026-12-03

### 新增

- **截图 OCR 导入**：上传订单截图 → 本地识别游戏名与成本价 → 人工确认后批量入库
  - `POST /api/v1/imports/analyze`：只出候选，不落库
  - `POST /api/v1/imports/confirm`：确认入库，重名跳过
- 纯本地推理（RapidOCR + onnxruntime），图片不出本机，不需要 API Key
- 前端导入弹窗：拖拽 / 选文件 / `Ctrl+V` 粘贴，识别结果可编辑，非游戏商品默认不勾选并写明原因

### 修复

- OCR 把价格小数位 `00` 认成 `db`（`¥248.db`）→ 小数位非数字按 0 处理
- 标题被 `…` 截断时压到价格行上 → 改用**左边界**判断同一行，避免整条丢失
- 价格与标题黏成一行（`…倍¥3.28`）→ 按字符占比切分

---

## [0.2.0] - 2026-12-03

### 变更

- **重构为分层架构**：src layout · Pydantic v2（`pydantic-settings`，`GPT_` 前缀）·
  SQLAlchemy 2.0 async · 依赖单向 `api → services → repositories → models`
- 事务边界收在 service 层，repository 只 `flush()` 不 `commit()`
- 领域异常 `NotFoundError` / `ValidationError` / `ServiceUnavailableError` 在 `main.py`
  统一翻译成 404 / 422 / 503，service 不依赖 FastAPI
- 主入口 `/api/v1`，同一套 router 再挂 `/api` 兼容旧路径

### 新增

- Dockerfile / docker-compose / healthcheck / Makefile
- pytest 用例覆盖接口层与业务计算

---

## [0.1.0] - 2026-12-03

### 新增

- 首版「玩账日记」：记录卡带与主机的买入成本，按行对比当前回收价算盈亏（**红赚绿亏**）
- 资产 CRUD、回收价录入、看板汇总
- APScheduler 每日 9:00 采集公开报价页
- Y2K 甜酷风界面，零 CDN 依赖
- 金额一律以 `int` **分** 存储，避免浮点误差
