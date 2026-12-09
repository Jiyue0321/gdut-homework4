"""LLMClient 的单元测试：请求参数、结构化解析与重试链路，全部不联网。"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from agent.config import LLMConfig
from agent.llm import LLMClient, LLMError
from agent.state import AnswerScore

CONFIG = LLMConfig("https://api.example.com/v1", "test-key", "test-model", use_mcp=False)
VALID = {
    "dimensions": {"系统设计": 3},
    "overall": 3,
    "evidence": "用了唯一索引",
    "comment": "讲到关键点",
}


class FakeCompletions:
    def __init__(self, outputs: list) -> None:
        self.outputs = list(outputs)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        output = self.outputs.pop(0)
        if isinstance(output, BaseException):
            raise output
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=output))]
        )


class FakeOpenAI:
    def __init__(self, outputs: list) -> None:
        self.chat = SimpleNamespace(completions=FakeCompletions(outputs))
        self.closed = False

    def close(self) -> None:
        self.closed = True


def make_client(monkeypatch, outputs: list) -> tuple[LLMClient, FakeOpenAI]:
    fake = FakeOpenAI(outputs)
    monkeypatch.setattr("agent.llm.OpenAI", lambda **_kwargs: fake)
    return LLMClient(CONFIG), fake


def test_client_requires_configured_key():
    with pytest.raises(LLMError, match="未配置大模型"):
        LLMClient(LLMConfig("https://api.example.com/v1", "", "test-model"))


def test_chat_json_sends_json_mode_and_appends_schema(monkeypatch):
    client, fake = make_client(monkeypatch, [json.dumps(VALID, ensure_ascii=False)])
    score = client.chat_json([{"role": "user", "content": "请打分"}], AnswerScore)

    assert score.overall == 3
    call = fake.chat.completions.calls[0]
    assert call["model"] == "test-model"
    assert call["response_format"] == {"type": "json_object"}
    assert call["stream"] is False
    assert call["messages"][0]["role"] == "system"
    assert "JSON" in call["messages"][0]["content"]
    assert "AnswerScore" in call["messages"][0]["content"]
    assert call["messages"][1]["content"] == "请打分"


def test_chat_json_feeds_validation_error_back_once(monkeypatch):
    client, fake = make_client(
        monkeypatch, ["这不是 JSON", json.dumps(VALID, ensure_ascii=False)]
    )
    score = client.chat_json([{"role": "user", "content": "请打分"}], AnswerScore)

    assert score.overall == 3
    assert len(fake.chat.completions.calls) == 2
    retry = fake.chat.completions.calls[1]["messages"]
    assert retry[-2] == {"role": "assistant", "content": "这不是 JSON"}
    assert "上一次输出不合法" in retry[-1]["content"]


def test_chat_json_retries_after_completion_exception(monkeypatch):
    client, fake = make_client(
        monkeypatch, [RuntimeError("网络抖动"), json.dumps(VALID, ensure_ascii=False)]
    )
    score = client.chat_json([{"role": "user", "content": "请打分"}], AnswerScore)

    assert score.overall == 3
    assert len(fake.chat.completions.calls) == 2


def test_chat_json_raises_after_two_failures(monkeypatch):
    client, fake = make_client(monkeypatch, ["坏输出", "还是坏输出"])
    with pytest.raises(LLMError, match="大模型调用失败"):
        client.chat_json([{"role": "user", "content": "请打分"}], AnswerScore)
    assert len(fake.chat.completions.calls) == 2


def test_close_delegates_to_openai_client(monkeypatch):
    client, fake = make_client(monkeypatch, [])
    client.close()
    assert fake.closed
