"""图片导入接口测试。

OCR 引擎用替身注入：测试不该依赖 onnxruntime 有没有装好，
也不该真的跑一遍模型（慢且结果会随模型版本漂移）。
"""

from __future__ import annotations

import pytest

from app.recognizers import OcrError
from app.recognizers.base import OcrLine, OcrResult
from app.services import import_service as import_service_module


class FakeEngine:
    """固定返回预设结果的假引擎。"""

    name = "fake-engine"

    def __init__(self, result: OcrResult) -> None:
        self._result = result
        self.calls = 0

    def read(self, image: bytes) -> OcrResult:
        self.calls += 1
        return self._result


def _line(text: str, x0: float, y0: float, x1: float, y1: float) -> OcrLine:
    return OcrLine(text=text, x0=x0, y0=y0, x1=x1, y1=y1)


def _result() -> OcrResult:
    lines = (
        _line("基本全新红色沙漠ps5港版首发", 250, 630, 760, 670),
        _line("¥248.00", 810, 626, 962, 666),
        _line("百度网盘Svip日卡支持极速下载倍", 250, 930, 830, 970),
        _line("¥3.28", 800, 925, 962, 965),
    )
    return OcrResult(lines=lines, width=1000, height=1000, engine="fake-engine")


@pytest.fixture
def fake_ocr(monkeypatch: pytest.MonkeyPatch) -> FakeEngine:
    engine = FakeEngine(_result())
    monkeypatch.setattr(import_service_module, "get_engine", lambda: engine)
    return engine


async def test_analyze_returns_candidates(client, fake_ocr: FakeEngine) -> None:
    resp = await client.post(
        "/api/v1/imports/analyze",
        files={"file": ("shot.jpg", b"fake-bytes", "image/jpeg")},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["engine"] == "fake-engine"
    assert data["price_count"] == 2
    assert data["kept_count"] == 1
    assert data["excluded_count"] == 1
    assert fake_ocr.calls == 1

    game = data["items"][0]
    assert game["name"].startswith("红色沙漠")
    assert game["platform"] == "PS5"
    assert game["cost_price"] == 24800
    assert game["keep"] is True
    assert game["duplicate"] is False

    virtual = data["items"][1]
    assert virtual["keep"] is False
    assert "虚拟商品" in virtual["reason"]


async def test_analyze_marks_duplicate(client, fake_ocr: FakeEngine) -> None:
    await client.post(
        "/api/v1/games",
        json={"name": "红色沙漠", "platform": "PS5", "category": "cartridge", "cost_price": 24800},
    )

    resp = await client.post(
        "/api/v1/imports/analyze",
        files={"file": ("shot.jpg", b"fake-bytes", "image/jpeg")},
    )
    data = resp.json()
    game = data["items"][0]
    assert game["duplicate"] is True
    assert game["keep"] is False  # 重名默认不勾选
    assert data["kept_count"] == 0


async def test_analyze_series_name_is_not_duplicate(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """识别成系列名时不该判为重复。

    库里写的是「塞尔达传说 王国之泪」，截图被截断后只能认出系列名
    「塞尔达传说」。这是另一作，不是重复——判成重复会让人以为记过账而漏记。
    """
    engine = FakeEngine(
        OcrResult(
            lines=(
                _line("任天堂 游戏卡带NS塞尔", 250, 630, 700, 670),
                _line("¥313.00", 810, 626, 962, 666),
            ),
            width=1000,
            height=1000,
            engine="fake-engine",
        )
    )
    monkeypatch.setattr(import_service_module, "get_engine", lambda: engine)

    await client.post(
        "/api/v1/games",
        json={
            "name": "塞尔达传说 王国之泪",
            "platform": "NS",
            "category": "cartridge",
            "cost_price": 31300,
        },
    )

    resp = await client.post(
        "/api/v1/imports/analyze?online=false",
        files={"file": ("shot.jpg", b"fake-bytes", "image/jpeg")},
    )
    data = resp.json()
    game = data["items"][0]
    assert game["duplicate"] is False
    assert game["keep"] is True


async def test_analyze_offline_switch(client, fake_ocr: FakeEngine) -> None:
    """`online=false` 时服务端完全离线，只靠本地别名表。"""
    resp = await client.post(
        "/api/v1/imports/analyze?online=false",
        files={"file": ("shot.jpg", b"fake-bytes", "image/jpeg")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["lookup_online"] is False
    assert data["lookup_filled"] == 0


async def test_analyze_returns_name_metadata(client, fake_ocr: FakeEngine) -> None:
    """前端要靠这些字段渲染「平台 · 类型 · 补全状态」。"""
    resp = await client.post(
        "/api/v1/imports/analyze",
        files={"file": ("shot.jpg", b"fake-bytes", "image/jpeg")},
    )
    game = resp.json()["items"][0]
    assert game["name"] == "红色沙漠"
    assert game["name_raw"] == "红色沙漠"
    assert game["platform"] == "PS5"
    assert game["platform_label"] == "PlayStation 5"
    assert game["category_label"] == "卡带 / 光盘"
    assert game["truncated"] is False
    assert game["candidates"] == []
    assert game["raw_title"]  # 原始标题要留着供人工核对


class FakeResolver:
    """替身：不打网络，固定返回一个「补全成功」的结果。"""

    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    async def aclose(self) -> None:
        pass

    async def resolve(self, name: str, *, truncated: bool = False, force: bool = False):
        from app.services import ResolveOutcome

        return ResolveOutcome(
            name="黑神话：悟空",
            candidates=["黑神话：白骨之后"],
            source="moegirl",
            filled=True,
            note="已按萌娘百科补全",
        )


async def test_resolve_endpoint(client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(import_service_module, "TitleResolver", FakeResolver)

    resp = await client.post(
        "/api/v1/imports/resolve",
        json={"name": "黑神话", "platform": "PS5", "force": True},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "黑神话：悟空"
    assert body["filled"] is True
    assert body["source_label"] == "萌娘百科"
    assert body["candidates"] == ["黑神话：白骨之后"]


async def test_resolve_rejects_blank_name(client) -> None:
    resp = await client.post("/api/v1/imports/resolve", json={"name": "  "})
    assert resp.status_code == 422


async def test_analyze_rejects_non_image(client, fake_ocr: FakeEngine) -> None:
    resp = await client.post(
        "/api/v1/imports/analyze",
        files={"file": ("a.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 422
    assert "只支持图片" in resp.json()["detail"]


async def test_analyze_rejects_empty_file(client, fake_ocr: FakeEngine) -> None:
    resp = await client.post(
        "/api/v1/imports/analyze",
        files={"file": ("a.jpg", b"", "image/jpeg")},
    )
    assert resp.status_code == 422


async def test_analyze_reports_engine_unavailable(client, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> None:
        raise OcrError("引擎没装好")

    monkeypatch.setattr(import_service_module, "get_engine", boom)

    resp = await client.post(
        "/api/v1/imports/analyze",
        files={"file": ("shot.jpg", b"fake-bytes", "image/jpeg")},
    )
    assert resp.status_code == 503
    assert resp.json()["detail"] == "引擎没装好"


async def test_confirm_creates_assets(client, fake_ocr: FakeEngine) -> None:
    payload = {
        "items": [
            {
                "name": "红色沙漠",
                "platform": "PS5",
                "category": "cartridge",
                "cost_price": 24800,
            },
            {
                "name": "Switch 动物迷城",
                "platform": "NS",
                "category": "cartridge",
                "cost_price": 35800,
            },
        ]
    }
    resp = await client.post("/api/v1/imports/confirm", json=payload)
    assert resp.status_code == 200
    assert resp.json() == {"created": 2, "skipped": 0, "errors": []}

    board = (await client.get("/api/v1/board")).json()
    assert len(board["rows"]) == 2
    assert board["summary"]["total_cost"] == 60600


async def test_confirm_skips_duplicate(client) -> None:
    item = {"name": "红色沙漠", "platform": "PS5", "category": "cartridge", "cost_price": 24800}
    first = await client.post("/api/v1/imports/confirm", json={"items": [item]})
    assert first.json()["created"] == 1

    second = await client.post("/api/v1/imports/confirm", json={"items": [item]})
    body = second.json()
    assert body["created"] == 0
    assert body["skipped"] == 1
    assert "已存在" in body["errors"][0]


async def test_confirm_requires_items(client) -> None:
    resp = await client.post("/api/v1/imports/confirm", json={"items": []})
    assert resp.status_code == 422
