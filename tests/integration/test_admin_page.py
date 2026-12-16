"""只读后台页与运行观测的测试。

后台页是独立脚本，用 AppTest 直接跑；观测层是纯 Python，单独测。
页面用 HTML 渲染表格与统计卡，断言直接对渲染出的 HTML 文本做匹配。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agent.telemetry import CountingChat, InstrumentedTools, Recorder, get_recorder
from ui.admin import render as render_admin

TIMEOUT = 90


# ---------------------------------------------------------------- 观测层


class _FakeLLM:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def chat_json(self, messages, schema, **kwargs):
        if self.fail:
            raise RuntimeError("模型挂了")
        return {"ok": True}


class _FakeTools:
    def pick_questions(self, *args, **kwargs):
        return [{"id": "hr-01"}, {"id": "hr-02"}]

    def export_report(self, filename: str, content: str):
        return {"path": filename, "bytes": len(content.encode())}

    def boom(self):
        raise ValueError("工具出错")


def test_recorder_counts_llm_and_tool_calls():
    recorder = Recorder()
    chat = CountingChat(_FakeLLM(), recorder)
    tools = InstrumentedTools(_FakeTools(), recorder)

    chat.chat_json([], type("ResumeProfile", (), {}))
    tools.pick_questions()
    tools.export_report("a.md", "内容")

    summary = recorder.summary()
    assert summary["llm_calls"] == 1
    assert summary["tool_calls"] == 2
    assert summary["llm_errors"] == 0
    assert summary["unique_tools"] == 2


def test_recorder_marks_failures_without_changing_behaviour():
    recorder = Recorder()
    chat = CountingChat(_FakeLLM(fail=True), recorder)
    tools = InstrumentedTools(_FakeTools(), recorder)

    with pytest.raises(RuntimeError):
        chat.chat_json([], type("X", (), {}))
    with pytest.raises(ValueError):
        tools.boom()

    assert recorder.summary()["llm_errors"] == 1
    assert any(row["级别"] == "ERROR" for row in recorder.rows())
    assert recorder.summary()["tool_calls"] == 1


def test_instrumented_tools_pass_through_non_callables():
    recorder = Recorder()
    inner = _FakeTools()
    inner.threshold = 3
    assert InstrumentedTools(inner, recorder).threshold == 3


def test_recorder_event_limit_keeps_latest():
    from agent.telemetry import MAX_EVENTS

    recorder = Recorder()
    for i in range(MAX_EVENTS + 20):
        recorder.note(f"事件 {i}")
    assert len(recorder.events) == MAX_EVENTS
    assert recorder.events[-1]["message"] == f"事件 {MAX_EVENTS + 19}"


def test_rows_are_localized_for_display():
    recorder = Recorder()
    recorder.note_tool("pick_questions", 0.012, detail="count=2")
    row = recorder.rows()[0]
    assert row["类型"] == "工具"
    assert row["耗时(ms)"] == 12
    assert "count=2" in row["内容"]


def test_recorder_load_log_restores_and_clear_resets():
    """重启后从持久化日志恢复累计值；没有数据时保持空白，不抛异常。"""
    recorder = Recorder()
    recorder.load_log(None)
    assert recorder.events == []

    recorder.load_log(
        {
            "summary": {"llm_calls": 3, "tool_calls": 2, "llm_errors": 1},
            "events": [
                {
                    "time": "10:00:00",
                    "level": "INFO",
                    "kind": "tool",
                    "message": "tool pick_questions",
                    "duration_ms": 5,
                }
            ],
        }
    )
    summary = recorder.summary()
    assert (summary["llm_calls"], summary["tool_calls"], summary["llm_errors"]) == (3, 2, 1)
    assert recorder.events[0]["message"] == "tool pick_questions"

    recorder.clear()
    assert recorder.events == []
    assert recorder.summary()["llm_calls"] == 0


def test_detail_summarises_tool_results():
    from agent.telemetry import _detail

    assert _detail({"questions": [1, 2]}) == "count=2"
    assert _detail({"count": 4}) == "count=4"
    assert _detail({"other": 1}) == "keys=1"
    assert _detail(3) == ""
    assert _detail("  文本  ") == "文本"


def test_counting_chat_passes_through_other_attributes():
    recorder = Recorder()
    inner = _FakeLLM()
    inner.temperature = 0.2
    assert CountingChat(inner, recorder).temperature == 0.2


def test_get_recorder_uses_streamlit_session_state(monkeypatch):
    """不给 st 模块时自动 import streamlit，并在会话状态里复用同一个记录器。"""
    from types import SimpleNamespace
    import sys

    fake = SimpleNamespace(session_state={})
    monkeypatch.setitem(sys.modules, "streamlit", fake)

    recorder = get_recorder()
    assert fake.session_state["telemetry"] is recorder
    assert get_recorder() is recorder


# ---------------------------------------------------------------- 后台页


def _page_html(page: AppTest) -> str:
    return " ".join(str(m.value) for m in page.markdown)


def _open(page: AppTest, tab: str) -> AppTest:
    page.button(key=f"nav_{tab}").click()
    page.run()
    return page


@pytest.fixture
def admin() -> AppTest:
    page = AppTest.from_string("from ui.admin import render\nrender()", default_timeout=TIMEOUT)
    page.run()
    return page


def test_admin_page_runs_without_session(admin: AppTest):
    assert not admin.exception, [e.value for e in admin.exception]
    labels = [b.label for b in admin.button]
    assert labels[:4] == ["数据概览", "题库管理", "系统配置", "运行日志"]


def test_overview_shows_real_bank_stats(admin: AppTest):
    html = _page_html(admin)
    assert ">98<" in html
    assert "题库参考题" in html
    assert ">9<" in html
    assert ">14<" in html  # MCP 工具数由源码实时统计


def test_overview_marks_persistence_as_placeholder(admin: AppTest):
    html = _page_html(admin)
    assert "占位 · 待 V2.2" in html
    assert "数据占位版" in html
    # 汇总指标仍明确标注为占位，不能伪装成真实数据
    assert "跨会话汇总指标" in html


def test_overview_lists_persisted_history(admin: AppTest):
    from agent.store import InterviewRecord, MemoryStore

    store = MemoryStore()
    store.save_interview(InterviewRecord(
        id="demo-1",
        role="后端开发实习生",
        industry="互联网后端",
        phase="interview",
        total_questions=6,
        answered=1,
    ))
    admin.session_state["store"] = store
    admin.run()
    html = _page_html(admin)
    assert "后端开发实习生" in html
    assert "1 / 6" in html
    assert "面试进行中" in html


def test_bank_tab_lists_real_questions(admin: AppTest):
    page = _open(admin, "bank")
    assert not page.exception
    html = _page_html(page)
    assert "hr-01" in html
    assert "当前显示" in html


def test_bank_filter_narrows_rows(admin: AppTest):
    page = _open(admin, "bank")
    page.selectbox(key="f_industry").select("互联网后端")
    page.selectbox(key="f_agent").select("tech")
    page.run()
    assert not page.exception
    html = _page_html(page)
    match = re.search(r"当前显示 <b>(\d+)</b> / 98 题", html)
    assert match, "找不到计数"
    shown = int(match.group(1))
    assert 0 < shown < 98
    # 过滤后不应再出现其它行业的题号行
    assert "tech-08" not in html  # 前端题，被行业过滤排除


def test_bank_keyword_filter_matches_competency(admin: AppTest):
    page = _open(admin, "bank")
    page.text_input(key="f_keyword").set_value("岗位动机")
    page.run()
    html = _page_html(page)
    match = re.search(r"当前显示 <b>(\d+)</b> / 98 题", html)
    assert match and int(match.group(1)) > 0


def test_bank_export_button_enabled_only_with_rows(admin: AppTest):
    page = _open(admin, "bank")
    page.text_input(key="f_keyword").set_value("绝对不存在的关键词xyz")
    page.run()
    assert page.download_button[0].disabled


def test_config_tab_masks_api_key(admin: AppTest):
    page = _open(admin, "config")
    assert not page.exception
    key_input = page.text_input(key="cfg_key")
    assert key_input.disabled
    assert "****" in key_input.value or key_input.value == "未配置"

    from agent.config import load_config

    key = load_config().api_key
    if key and key.isascii() and len(key) > 8:
        assert key not in _page_html(page)


def test_config_toggles_are_readonly(admin: AppTest):
    page = _open(admin, "config")
    assert page.toggle, "配置页应展示只读开关"
    assert all(t.disabled for t in page.toggle)


def test_logs_tab_starts_empty(admin: AppTest):
    page = _open(admin, "logs")
    html = _page_html(page)
    assert "暂无记录" in html
    assert "ms-log" in html


def test_logs_tab_renders_recorded_events(admin: AppTest):
    page = _open(admin, "logs")
    recorder = page.session_state["telemetry"]
    recorder.note_llm("ResumeProfile", 1.7)
    recorder.note_tool("pick_questions", 0.02, detail="count=2")
    page.run()
    html = _page_html(page)
    assert "llm chat_json schema=ResumeProfile ok" in html
    assert "tool pick_questions" in html


def test_nav_uses_session_state(admin: AppTest):
    page = _open(admin, "logs")
    assert page.session_state["admin_tab"] == "logs"
    page = _open(page, "overview")
    assert page.session_state["admin_tab"] == "overview"


# ---------------------------------------------------------------- 概览降级分支


def _session_with_one_turn():
    from agent.orchestrator import InterviewConfig, Orchestrator
    from agent.tools import LocalTools
    from tests.conftest import JD_TEXT, RESUME_TEXT, build_fake_llm

    orchestrator = Orchestrator(build_fake_llm(), LocalTools(), InterviewConfig())
    session = orchestrator.start(RESUME_TEXT, JD_TEXT, "后端开发实习生")
    return orchestrator.answer(session, "我用唯一索引保证幂等，压测 QPS 从 200 提到 900。")


def test_overview_renders_current_session_detail(admin: AppTest):
    session = _session_with_one_turn()
    session.report_data = {
        "overall_score": 4.2,
        "verdict": "基本达标",
        "dimensions": {"系统设计": 4.0},
    }
    admin.session_state["session"] = session
    admin.run()

    assert not admin.exception, [e.value for e in admin.exception]
    html = _page_html(admin)
    assert "当前加权总分" in html
    assert "最终总分" in html
    assert "逐题得分" in html
    assert "系统设计" in html


def test_overview_notes_history_read_failure(admin: AppTest):
    class _BrokenStore:
        name = "memory"

        def history(self, _limit: int = 10):
            raise RuntimeError("存储故障")

    admin.session_state["store"] = _BrokenStore()
    admin.run()

    assert not admin.exception, [e.value for e in admin.exception]
    assert "历史记录读取失败" in _page_html(admin)


def test_overview_notes_missing_persistence(admin: AppTest):
    from agent.store import NullStore

    admin.session_state["store"] = NullStore()
    admin.run()

    assert not admin.exception, [e.value for e in admin.exception]
    assert "未配置持久化存储" in _page_html(admin)


def test_overview_notes_empty_sections(admin: AppTest):
    """没有作答、没有报告维度、也没有历史记录时，各分区给出占位文案而不是空白。"""
    from agent.orchestrator import InterviewSession
    from agent.store import MemoryStore

    admin.session_state["session"] = InterviewSession()
    admin.session_state["store"] = MemoryStore()
    admin.run()

    assert not admin.exception, [e.value for e in admin.exception]
    html = _page_html(admin)
    assert "面试结束后这里显示" in html
    assert "尚无作答记录" in html
    assert "还没有历史记录" in html


def test_admin_helpers_cover_display_edges(monkeypatch):
    from pathlib import Path

    from agent.state import Phase
    from ui.admin import (
        _aggregate,
        _level,
        _phase_label,
        _provider_of,
        _short_time,
        _tool_count,
        mask_key,
    )

    assert mask_key("") == "未配置"
    assert mask_key("short") == "sk-****"
    assert mask_key("abcdefghijkl") == "abc****ijkl"
    assert _provider_of("https://unknown.example/v1") == "自定义"

    from agent.config import PROVIDERS

    provider, preset = next(iter(PROVIDERS.items()))
    assert _provider_of(preset["base_url"]) == provider

    monkeypatch.setattr(Path, "read_text", lambda *_a, **_k: (_ for _ in ()).throw(OSError()))
    assert _tool_count() == 0

    assert _phase_label(None) == "未开始"
    assert _phase_label(Phase.REPORT) == "已出报告"
    assert _short_time(None) == "—"
    assert [_level(score) for score in (4.5, 3.0, 2.1, 1.0)] == ["优秀", "达标", "偏弱", "不足"]

    session = _session_with_one_turn()
    aggregate = _aggregate(session.turn_records(), session.weights())
    assert 0 <= aggregate["overall_score"] <= 5
    assert aggregate["verdict"]
