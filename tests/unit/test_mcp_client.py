"""MCP 客户端与工具封装的单元测试：不启动子进程，全部用假会话。"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from agent.config import LLMConfig
from agent.mcp_client import MCPToolClient, ToolError
from agent.tools import LocalTools, MCPTools, open_tools


class FakeSession:
    def __init__(self, result=None, tools: list[str] | None = None) -> None:
        self.result = result
        self.tool_names = tools or []

    async def call_tool(self, name: str, arguments: dict):
        return self.result

    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in self.tool_names])


def make_client(session: FakeSession, tool_names: list[str]) -> MCPToolClient:
    client = MCPToolClient()
    client._session = session
    client._tool_names = list(tool_names)
    return client


def test_unknown_tool_returns_readable_error():
    client = make_client(FakeSession(), [])
    assert asyncio.run(client.call_tool("nope", {})) == "错误：不存在名为 nope 的工具"


def test_call_tool_joins_text_blocks():
    result = SimpleNamespace(
        content=[
            SimpleNamespace(type="text", text="第一段"),
            SimpleNamespace(type="image", text="忽略"),
            SimpleNamespace(type="text", text="第二段"),
        ],
        is_error=False,
    )
    client = make_client(FakeSession(result=result), ["echo"])
    assert asyncio.run(client.call_tool("echo", {})) == "第一段\n第二段"


def test_call_tool_marks_empty_and_error_output():
    empty = SimpleNamespace(content=[], is_error=False)
    client = make_client(FakeSession(result=empty), ["echo"])
    assert asyncio.run(client.call_tool("echo", {})) == "(工具无文本输出)"

    failed = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="索引越界")], is_error=True
    )
    client = make_client(FakeSession(result=failed), ["echo"])
    assert asyncio.run(client.call_tool("echo", {})).startswith("工具执行出错：索引越界")


def test_call_tool_json_parses_and_rejects_errors():
    ok = SimpleNamespace(
        content=[SimpleNamespace(type="text", text='{"score": 4}')], is_error=False
    )
    client = make_client(FakeSession(result=ok), ["score"])
    assert asyncio.run(client.call_tool_json("score", {})) == {"score": 4}

    bad_json = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="不是 JSON")], is_error=False
    )
    client = make_client(FakeSession(result=bad_json), ["score"])
    with pytest.raises(ToolError, match="不是 JSON"):
        asyncio.run(client.call_tool_json("score", {}))

    failed = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="服务崩溃")], is_error=True
    )
    client = make_client(FakeSession(result=failed), ["score"])
    with pytest.raises(ToolError, match="工具执行出错"):
        asyncio.run(client.call_tool_json("score", {}))


def test_refresh_reads_tool_names():
    session = FakeSession(tools=["a", "b"])
    client = make_client(session, [])
    assert asyncio.run(client.refresh()) == ["a", "b"]
    assert asyncio.run(client.list_tool_names()) == ["a", "b"]


def test_mcp_text_tool_raises_on_error_prefix():
    class FakeClient:
        async def call_tool(self, _name: str, _arguments: dict) -> str:
            return "错误：路径越界"

    with pytest.raises(ToolError, match="路径越界"):
        asyncio.run(MCPTools._call_text_async(FakeClient(), "render_report_md", {}))


def test_open_tools_follows_use_mcp_flag():
    assert isinstance(open_tools(LLMConfig("https://x/v1", "k", "m", use_mcp=False)), LocalTools)
    assert isinstance(open_tools(LLMConfig("https://x/v1", "k", "m", use_mcp=True)), MCPTools)
