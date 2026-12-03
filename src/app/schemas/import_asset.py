"""图片导入的请求 / 响应契约。

识别结果统一走这套结构，前端拿到就能直接渲染成「可编辑的确认表格」——
识别只是候选，用户点确认才算入库，避免 OCR 认错就把账记歪。

名称分三层存放，前端可以逐层展示：

- ``raw_title``：OCR 拼出来的原始标题（「任天堂Switch游戏卡带NS 塞尔...」）
- ``name_raw``：剥掉品牌/品类/平台/成色后的本名（「塞尔达传说」）
- ``name``：经过联网补全后的建议名（通常与 ``name_raw`` 相同）
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .game import Category, GameCreate

CATEGORY_LABELS: dict[str, str] = {
    "cartridge": "卡带 / 光盘",
    "console": "主机",
    "device": "数码设备",
}


class RecognizedItem(BaseModel):
    """截图里识别出的一件商品。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(description="建议使用的名称（本地清洗 + 联网补全）")
    name_raw: str = Field(default="", description="本地清洗后的名称，未做联网补全")
    platform: str = Field(default="", description="NS / NS2 / PS5 / PS4 / PSV / XBOX / PC")
    platform_label: str = Field(default="", description="平台全称，如 Switch 2")
    category: Category = Field(default="cartridge", description="猜测的类别")
    category_label: str = Field(default="", description="类别中文名，如「卡带 / 光盘」")
    cost_price: int = Field(default=0, ge=0, description="识别到的价格，单位：分")
    keep: bool = Field(default=True, description="建议是否导入（False=被规则过滤）")
    reason: str | None = Field(default=None, description="被过滤的原因")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="识别置信度")
    raw_title: str = Field(default="", description="OCR 拼出来的原始标题，供人工核对")
    duplicate: bool = Field(default=False, description="库里是否已有同名资产")

    # --- 名称补全 ---
    truncated: bool = Field(default=False, description="原标题被省略号截断，名字可能不完整")
    candidates: list[str] = Field(
        default_factory=list, description="相近的完整名，前端可做成一键切换的候选"
    )
    source: str = Field(default="", description="补全数据源代码：moegirl / steam / vndb / cache")
    source_label: str = Field(default="", description="补全数据源中文名，如「萌娘百科」")
    note: str = Field(default="", description="补全说明，如「已按萌娘百科补全」")


class ImportAnalysis(BaseModel):
    """一次识别分析的完整结果。"""

    items: list[RecognizedItem] = Field(default_factory=list)
    total_lines: int = Field(default=0, description="OCR 认出的文本行数")
    price_count: int = Field(default=0, description="识别到的价格个数")
    kept_count: int = Field(default=0, description="建议导入的数量")
    excluded_count: int = Field(default=0, description="被过滤的数量")
    engine: str = Field(default="", description="实际使用的识别引擎")
    warnings: list[str] = Field(default_factory=list)

    # --- 联网补全的元信息 ---
    lookup_online: bool = Field(default=False, description="本次是否启用了联网补全")
    lookup_filled: int = Field(default=0, description="有几个名字被补全了")
    lookup_candidates: int = Field(default=0, description="共给出多少条候选供选择")


class ImportConfirmRequest(BaseModel):
    """确认导入：只提交用户在表格里保留的那些行。"""

    items: list[GameCreate] = Field(default_factory=list, max_length=200)


class ImportConfirmResult(BaseModel):
    """导入结果。"""

    created: int = Field(default=0, description="实际新增的资产数")
    skipped: int = Field(default=0, description="因重名等原因跳过的数量")
    errors: list[str] = Field(default_factory=list)


class TitleResolveRequest(BaseModel):
    """单个名称的补全请求（用户在表格里改了名字后点「再查一次」）。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120, description="要补全的名称")
    platform: str = Field(default="", max_length=20, description="已知平台，仅作上下文")
    force: bool = Field(default=True, description="True=忽略长度限制，强制查一次")


class TitleResolveResponse(BaseModel):
    """单个名称的补全结果。"""

    name: str = Field(description="建议名称（补全成功则是完整名）")
    candidates: list[str] = Field(default_factory=list, description="其它相近条目")
    source: str = Field(default="", description="数据源代码")
    source_label: str = Field(default="", description="数据源中文名")
    filled: bool = Field(default=False, description="名字是否真的被改了")
    note: str = Field(default="", description="给人看的说明")
