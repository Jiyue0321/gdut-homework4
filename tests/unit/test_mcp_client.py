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


class _Done:
    def result(self, timeout=None):
        if getattr(self, "error", None) is not None:
            raise self.error
        return None


def _stub_reset_scheduler(monkeypatch, module: str, error: Exception | None = None):
    """替换 ``run_coroutine_threadsafe``：同步跑完 reset 协程并返回假 Future。"""

    def fake(coro, loop):
        try:
            asyncio.run(coro)
        except Exception as exc:  # pragma: no cover - 模拟 reset 自身失败
            error_seen = exc
        else:
            error_seen = error
        done = _Done()
        done.error = error_seen
        return done

    monkeypatch.setattr(f"{module}.asyncio.run_coroutine_threadsafe", fake)


class _CrashOnceServer:
    def __init__(self) -> None:
        self.failures = 1
        self.resets = 0

    def _ensure_loop(self):
        return object()

    async def reset(self) -> None:
        self.resets += 1

    def run(self, factory):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("子进程崩溃")
        return factory(None)


def test_mcp_tool_resets_and_retries_after_subprocess_crash(monkeypatch):
    server = _CrashOnceServer()
    _stub_reset_scheduler(monkeypatch, "agent.tools")
    monkeypatch.setattr(MCPTools, "_server", lambda self: server)

    assert MCPTools()._run(lambda _client: "ok") == "ok"
    assert server.resets == 1
    assert server.failures == 0


def test_mcp_tool_still_retries_when_reset_fails(monkeypatch):
    """reset 本身失败（管道已断）也要吞掉异常，再试一次调用。"""
    server = _CrashOnceServer()
    _stub_reset_scheduler(monkeypatch, "agent.tools", error=RuntimeError("reset 失败"))
    monkeypatch.setattr(MCPTools, "_server", lambda self: server)

    assert MCPTools()._run(lambda _client: "ok") == "ok"
    assert server.resets == 1


def test_server_process_reset_closes_stack_and_clears_session():
    from agent.mcp_client import _ServerProcess

    server = _ServerProcess("x")
    closed: list[bool] = []

    class Stack:
        async def aclose(self):
            closed.append(True)

    server._stack = Stack()
    server._session = object()
    server._tool_names = ["a"]

    asyncio.run(server.reset())

    assert closed == [True]
    assert server._stack is None
    assert server._session is None
    assert server.tool_names == []


def test_server_process_reset_swallows_close_errors():
    from agent.mcp_client import _ServerProcess

    server = _ServerProcess("x")

    class BrokenStack:
        async def aclose(self):
            raise RuntimeError("管道已断开")

    server._stack = BrokenStack()
    asyncio.run(server.reset())  # 不应抛异常
    assert server._stack is None


def test_server_process_shutdown_stops_running_loop(monkeypatch):
    from agent.mcp_client import _ServerProcess

    server = _ServerProcess("x")
    stopped: list[bool] = []

    class Loop:
        def is_running(self) -> bool:
            return True

        def call_soon_threadsafe(self, _fn) -> None:
            stopped.append(True)

        def stop(self) -> None:
            pass

    server._loop = Loop()
    _stub_reset_scheduler(monkeypatch, "agent.mcp_client")

    server.shutdown()

    assert server._loop is None
    assert stopped == [True]


def test_server_process_shutdown_swallows_reset_failure(monkeypatch):
    """退出时 reset 超时或失败不能阻塞进程退出。"""
    from agent.mcp_client import _ServerProcess

    server = _ServerProcess("x")
    stopped: list[bool] = []

    class Loop:
        def is_running(self) -> bool:
            return True

        def call_soon_threadsafe(self, _fn) -> None:
            stopped.append(True)

        def stop(self) -> None:
            pass

    server._loop = Loop()
    _stub_reset_scheduler(monkeypatch, "agent.mcp_client", error=RuntimeError("reset 失败"))

    server.shutdown()

    assert server._loop is None
    assert stopped == [True]


def test_server_process_shutdown_without_loop_is_noop():
    from agent.mcp_client import _ServerProcess

    server = _ServerProcess("x")
    server.shutdown()  # 从未启动过：直接返回
    assert server._loop is None
