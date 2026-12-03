"""「登录采集」窗口的启动结果。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class LoginLaunch(BaseModel):
    """拉起登录窗口的返回值（脚本是独立进程，不等它结束）。"""

    started: bool = Field(description="窗口是否已经拉起来")
    message: str = Field(default="", description="给用户看的一句话")
