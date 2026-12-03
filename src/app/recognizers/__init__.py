"""图片识别：OCR 引擎抽象 + 商品/价格解析 + 名称清洗。

对外暴露四样东西：``get_engine`` / ``parse_items`` / ``clean`` / ``OcrError``，
业务层不需要知道底下是 RapidOCR 还是别的实现，也不需要知道名称怎么剥噪声。
"""

from .base import OcrEngine, OcrError, OcrLine, OcrResult
from .rapid_ocr import RapidOcrEngine, get_engine
from .text_parser import ParsedItem, extract_prices, parse_items
from .title_cleaner import (
    PLATFORM_LABELS,
    CleanedTitle,
    clean,
    detect_platform,
    is_truncated,
    strip_noise,
)

__all__ = [
    "PLATFORM_LABELS",
    "CleanedTitle",
    "OcrEngine",
    "OcrError",
    "OcrLine",
    "OcrResult",
    "ParsedItem",
    "RapidOcrEngine",
    "clean",
    "detect_platform",
    "extract_prices",
    "get_engine",
    "is_truncated",
    "parse_items",
    "strip_noise",
]
