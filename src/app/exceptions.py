"""领域异常。

业务层抛这些异常，由 API 层统一翻译成 HTTP 状态码——
这样 service 不依赖 FastAPI，可以脱离 Web 框架单独测试与复用。
"""

from __future__ import annotations


class DomainError(Exception):
    """领域异常基类。"""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class NotFoundError(DomainError):
    """请求的资源不存在（映射为 404）。"""


class ValidationError(DomainError):
    """业务规则校验失败（映射为 422）。"""


class ServiceUnavailableError(DomainError):
    """依赖的能力当前不可用，比如 OCR 引擎没装好（映射为 503）。"""
