"""图片识别：OCR 引擎抽象 + 商品/价格解析。

对外只暴露三样东西：``get_engine`` / ``parse_items`` / ``OcrError``，
业务层不需要知道底下是 RapidOCR 还是别的实现。
"""

from .base import OcrEngine, OcrError, OcrLine, OcrResult
from .rapid_ocr import RapidOcrEngine, get_engine
from .text_parser import ParsedItem, detect_platform, extract_prices, parse_items

__all__ = [
    "OcrEngine",
    "OcrError",
    "OcrLine",
    "OcrResult",
    "ParsedItem",
    "RapidOcrEngine",
    "detect_platform",
    "extract_prices",
    "get_engine",
    "parse_items",
]
