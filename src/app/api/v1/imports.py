"""图片导入接口。

三步走，刻意不合并成一个接口：

1. ``POST /imports/analyze``：上传截图 → 返回候选（不入库）
2. ``POST /imports/resolve``：单个名字重新联网补全（用户可以反复试）
3. ``POST /imports/confirm``：用户核对/修改后 → 批量入库

分开的好处是：识别错了不会自动写成错账，用户永远有一次确认机会；
补全不准也能单独重查，不用把整张图重新识别一遍。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, UploadFile

from ...config import settings
from ...dependencies import get_import_service
from ...exceptions import ValidationError
from ...schemas import (
    ImportAnalysis,
    ImportConfirmRequest,
    ImportConfirmResult,
    TitleResolveRequest,
    TitleResolveResponse,
)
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
        "`online=true`（默认）会把被截断的游戏名拿去公开资料库补全，"
        "补全结果只作建议，可关掉以完全离线运行。"
    ),
)
async def analyze(
    file: UploadFile = File(..., description="订单 / 报价截图（JPG / PNG / WebP）"),
    online: bool = Query(
        default=True,
        description="是否联网补全被截断的游戏名（服务端 GPT_LOOKUP_ENABLED=false 时强制关闭）",
    ),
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

    return await service.analyze(data, online=online)


@router.post(
    "/resolve",
    response_model=TitleResolveResponse,
    summary="补全单个游戏名",
    description=(
        "拿一个（可能被截断的）名字去公开资料库查完整写法。"
        "返回最佳建议 + 若干候选，前端可做成一键切换。"
    ),
)
async def resolve(
    payload: TitleResolveRequest,
    service: ImportService = Depends(get_import_service),
) -> TitleResolveResponse:
    return await service.resolve_one(
        payload.name,
        platform=payload.platform,
        force=payload.force,
    )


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
