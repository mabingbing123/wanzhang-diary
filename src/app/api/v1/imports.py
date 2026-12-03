"""图片导入接口。

两步走，刻意不合并成一个接口：
1. ``POST /imports/analyze``：上传截图 → 返回候选（不入库）
2. ``POST /imports/confirm``：用户核对/修改后 → 批量入库

分开的好处是：识别错了不会自动写成错账，用户永远有一次确认机会。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from ...config import settings
from ...dependencies import get_import_service
from ...exceptions import ValidationError
from ...schemas import ImportAnalysis, ImportConfirmRequest, ImportConfirmResult
from ...services import ImportService

router = APIRouter(prefix="/imports", tags=["图片导入"])

_ALLOWED_SUFFIX = ("image/",)


@router.post(
    "/analyze",
    response_model=ImportAnalysis,
    summary="上传截图，识别其中的游戏与成本价",
    description=(
        "支持闲鱼/淘宝「买到的宝贝」列表、回收商报价页等截图。"
        "返回候选资产，**不会入库**；需再调用 /imports/confirm 确认。"
    ),
)
async def analyze(
    file: UploadFile = File(..., description="订单 / 报价截图（JPG / PNG / WebP）"),
    service: ImportService = Depends(get_import_service),
) -> ImportAnalysis:
    if file.content_type and not file.content_type.startswith(_ALLOWED_SUFFIX):
        raise ValidationError(f"只支持图片文件，收到的是 {file.content_type}")

    data = await file.read()
    if not data:
        raise ValidationError("图片内容为空")

    limit = settings.ocr_max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise ValidationError(f"图片太大（上限 {settings.ocr_max_upload_mb}MB）")

    return await service.analyze(data)


@router.post(
    "/confirm",
    response_model=ImportConfirmResult,
    summary="确认导入识别结果",
    description="只提交表格里保留的行；重名资产会被跳过。",
)
async def confirm(
    payload: ImportConfirmRequest,
    service: ImportService = Depends(get_import_service),
) -> ImportConfirmResult:
    return await service.confirm(payload.items)
