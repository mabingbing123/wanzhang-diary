"""图片导入的请求 / 响应契约。

识别结果统一走这套结构，前端拿到就能直接渲染成「可编辑的确认表格」——
识别只是候选，用户点确认才算入库，避免 OCR 认错就把账记歪。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .game import Category, GameCreate


class RecognizedItem(BaseModel):
    """截图里识别出的一件商品。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(description="清理后的名称（已去掉成色前缀、平台代号）")
    platform: str = Field(default="", description="识别到的平台：NS / NS2 / PS5 / PS4 ...")
    category: Category = Field(default="cartridge", description="猜测的类别")
    cost_price: int = Field(default=0, ge=0, description="识别到的价格，单位：分")
    keep: bool = Field(default=True, description="建议是否导入（False=被规则过滤）")
    reason: str | None = Field(default=None, description="被过滤的原因")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="识别置信度")
    raw_title: str = Field(default="", description="OCR 拼出来的原始标题，供人工核对")
    duplicate: bool = Field(default=False, description="库里是否已有同名资产")


class ImportAnalysis(BaseModel):
    """一次识别分析的完整结果。"""

    items: list[RecognizedItem] = Field(default_factory=list)
    total_lines: int = Field(default=0, description="OCR 认出的文本行数")
    price_count: int = Field(default=0, description="识别到的价格个数")
    kept_count: int = Field(default=0, description="建议导入的数量")
    excluded_count: int = Field(default=0, description="被过滤的数量")
    engine: str = Field(default="", description="实际使用的识别引擎")
    warnings: list[str] = Field(default_factory=list)


class ImportConfirmRequest(BaseModel):
    """确认导入：只提交用户在表格里保留的那些行。"""

    items: list[GameCreate] = Field(default_factory=list, max_length=200)


class ImportConfirmResult(BaseModel):
    """导入结果。"""

    created: int = Field(default=0, description="实际新增的资产数")
    skipped: int = Field(default=0, description="因重名等原因跳过的数量")
    errors: list[str] = Field(default_factory=list)
