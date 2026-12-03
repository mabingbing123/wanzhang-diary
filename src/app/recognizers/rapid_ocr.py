"""RapidOCR 实现：中文识别准、纯 CPU、离线可跑、不联网。

选它的理由很实际：
- 模型随包分发，装完就能用，不需要注册任何云服务账号；
- 只依赖 onnxruntime，Windows / macOS / Linux 都能跑；
- 对截图这种「清晰、横排、印刷体」的场景，准确率足够。

注意：onnxruntime 在部分老 CPU 上会「导入即崩溃」（段错误）。
如果遇到，把版本降到 1.20.x 即可（pyproject 的 ocr extra 已做上限约束）。
"""

from __future__ import annotations

import logging
import threading
from functools import lru_cache

from .base import OcrEngine, OcrError, OcrLine, OcrResult

logger = logging.getLogger(__name__)


class RapidOcrEngine:
    """RapidOCR（onnxruntime 后端）包装器。"""

    name = "rapidocr-onnxruntime"

    def __init__(self, *, min_score: float = 0.5, max_side: int = 2000) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except Exception as exc:  # noqa: BLE001 - 依赖缺失或 so/dll 加载失败都算不可用
            raise OcrError(
                "文字识别引擎不可用（rapidocr-onnxruntime 未安装或加载失败）。"
                '请执行：pip install -e ".[ocr]"'
            ) from exc

        self._engine = RapidOCR()
        self._min_score = min_score
        self._max_side = max_side
        # 引擎内部有会复用的中间状态，串行调用最稳（本地单人使用，性能足够）
        self._lock = threading.Lock()

    def read(self, image: bytes) -> OcrResult:
        array, width, height = _decode(image, self._max_side)
        with self._lock:
            raw, _elapsed = self._engine(array)

        lines: list[OcrLine] = []
        for box, text, score in raw or []:
            try:
                xs = [float(point[0]) for point in box]
                ys = [float(point[1]) for point in box]
            except (TypeError, ValueError, IndexError):
                continue
            value = str(text).strip()
            if not value:
                continue
            try:
                conf = float(score)
            except (TypeError, ValueError):
                conf = 1.0
            if conf < self._min_score:
                continue
            lines.append(
                OcrLine(
                    text=value,
                    x0=min(xs),
                    y0=min(ys),
                    x1=max(xs),
                    y1=max(ys),
                    score=conf,
                )
            )

        logger.info("OCR 完成：%d 行文本（引擎 %s）", len(lines), self.name)
        return OcrResult(tuple(lines), width, height, self.name)


def _decode(image: bytes, max_side: int) -> tuple[object, int, int]:
    """解码图片并按需缩小；返回 (数组, 宽, 高)。

    手机截图动辄 2000+ 像素宽，缩到 ``max_side`` 以内能显著提速，
    对识别准确率几乎没有影响（文字仍然远大于检测下限）。
    """
    try:
        import cv2
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        raise OcrError("缺少图片解码依赖（opencv / numpy），请安装 ocr 依赖") from exc

    if not image:
        raise OcrError("图片内容为空")

    buffer = np.frombuffer(image, dtype=np.uint8)
    array = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if array is None:
        raise OcrError("图片无法解码，请换成 JPG / PNG 格式的截图")

    height, width = array.shape[:2]
    long_side = max(height, width)
    if long_side > max_side:
        scale = max_side / long_side
        array = cv2.resize(
            array,
            (max(1, int(width * scale)), max(1, int(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
        height, width = array.shape[:2]

    return array, width, height


@lru_cache(maxsize=1)
def get_engine() -> OcrEngine:
    """返回全局唯一的引擎实例（加载模型有开销，进程内复用）。

    Raises:
        OcrError: 未安装依赖 / 配置里关闭了识别功能。
    """
    from ..config import settings

    if not settings.ocr_enabled:
        raise OcrError("图片识别已在配置中关闭（GPT_OCR_ENABLED=false）")

    return RapidOcrEngine(min_score=settings.ocr_min_score, max_side=settings.ocr_max_side)
