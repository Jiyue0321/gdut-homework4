from __future__ import annotations

import json
from pathlib import Path
from urllib.error import URLError

from streamlit.testing.v1 import AppTest

PAGE = Path(__file__).resolve().parents[2] / "pages" / "2_Vue前端.py"


class _Response:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args) -> bool:
        return False


def _run() -> AppTest:
    return AppTest.from_file(PAGE).run(timeout=20)


def test_connected_to_local_api(monkeypatch):
    monkeypatch.delenv("VUE_APP_URL", raising=False)
    monkeypatch.setattr(
        "urllib.request.urlopen", lambda *_args, **_kwargs: _Response({"configured": True})
    )
    app = _run()
    assert not app.exception
    assert any("已连接" in item.value for item in app.success)


def test_connected_but_model_not_configured(monkeypatch):
    monkeypatch.setattr(
        "urllib.request.urlopen", lambda *_args, **_kwargs: _Response({"configured": False})
    )
    app = _run()
    assert not app.exception
    assert any("未配置模型 API Key" in item.value for item in app.success)


def test_explicit_url_unreachable(monkeypatch):
    monkeypatch.setenv("VUE_APP_URL", "https://mockstar.invalid/")

    def fail(*_args, **_kwargs):
        raise URLError("unreachable")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    app = _run()
    assert not app.exception
    assert any("无法连接" in item.value for item in app.error)
    assert any("mockstar.invalid" in item.value for item in app.error)


def test_default_url_unreachable(monkeypatch):
    monkeypatch.delenv("VUE_APP_URL", raising=False)

    def fail(*_args, **_kwargs):
        raise URLError("unreachable")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    app = _run()
    assert not app.exception
    assert any("没有检测到 FastAPI" in item.value for item in app.warning)
