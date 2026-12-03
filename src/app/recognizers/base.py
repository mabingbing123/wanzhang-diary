"""图片 → 文本行 的抽象层。

这一层只做一件很笨的事：把图片变成「带坐标的文字」。
它不判断哪行是标题、哪行是价格——那是 ``text_parser`` 的活。

这样分层的好处是：换 OCR 引擎（RapidOCR / PaddleOCR / 云端视觉模型）
只要再实现一个 ``OcrEngine``，解析逻辑一行都不用改。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class OcrError(RuntimeError):
    """OCR 不可用：依赖没装、模型加载失败、图片解码失败等。

    这类错误属于「环境问题」而不是「用户输入问题」，
    上层会把它翻译成 503，并给出可操作的提示。
    """


@dataclass(frozen=True, slots=True)
class OcrLine:
    """一行识别结果。坐标单位为像素，原点在图片左上角。"""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    score: float = 1.0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def is_price_like(self) -> bool:
        """是否像价格文本（带货币符号）。用于排除把上一行价格误当标题。"""
        return "¥" in self.text or "￥" in self.text


@dataclass(frozen=True, slots=True)
class OcrResult:
    """一次识别的完整结果。"""

    lines: tuple[OcrLine, ...]
    width: int
    height: int
    engine: str

    def __bool__(self) -> bool:
        return bool(self.lines)


@runtime_checkable
class OcrEngine(Protocol):
    """OCR 引擎协议：实现 ``read`` 即可接入。"""

    name: str

    def read(self, image: bytes) -> OcrResult:
        """识别图片中的文字，返回带坐标的行。"""
        ...
