"""复盘报告页与面试主体的降级渲染测试。

页面依赖 Streamlit 运行时，所以用 AppTest 跑一个最小脚本，
再把构造好的会话与工具塞进 ``session_state``，逐条验证失败路径。
"""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from agent.orchestrator import InterviewSession
from agent.state import Phase
from agent.tools import LocalTools

TIMEOUT = 90

REPORT_SCRIPT = """
import streamlit as st

from ui.report import render_error, render_report

if st.session_state.get("probe_mode") == "error":
    render_error(st.session_state.get("probe_message", "导出失败"))
else:
    render_report(
        st.session_state["probe_session"],
        st.session_state["probe_tools"],
        export_name="面面俱到_测试_复盘报告_20261216",
    )
"""

INTERVIEW_PROBE_SCRIPT = """
import streamlit as st

from agent.orchestrator import InterviewSession
from agent.state import Phase
from ui.interview import interview_body, progress, render_analysis

mode = st.session_state.get("probe_mode", "empty")
if mode == "empty":
    progress(InterviewSession())
elif mode == "analysis":
    render_analysis(InterviewSession())
else:
    interview_body(InterviewSession(phase=Phase.REPORT))
"""


def _markdown(page: AppTest) -> str:
    return " ".join(str(item.value) for item in page.markdown)


def _report_session(**overrides) -> InterviewSession:
    data = {
        "overall_score": 3.5,
        "verdict": "基本达标",
        "dimensions": {},
        "warnings": [],
    }
    fields = {
        "phase": Phase.REPORT,
        "role_title": "后端开发实习生",
        "report_data": data,
        "turns": [],
        "radar": [],
        "cross_exam": None,
        "narrative": {"strengths": ["表达清楚"], "improvements": [], "action_plan": []},
        "error": "",
    }
    fields.update(overrides)
    return InterviewSession(**fields)


class _BrokenExportTools(LocalTools):
    def render_report_md(self, _report):
        raise RuntimeError("渲染器爆炸")


class _PlainPdfTools:
    """返回一个没有内嵌 TrueType 字体的 PDF，触发阅读器提示。"""

    def render_report_md(self, _report) -> str:
        return "# 报告"

    def render_report_pdf(self, _report) -> bytes:
        return b"%PDF-1.7\n"


@pytest.fixture
def report_page() -> AppTest:
    return AppTest.from_string(REPORT_SCRIPT, default_timeout=TIMEOUT)


def test_report_page_explains_missing_narrative_and_warnings(report_page: AppTest):
    session = _report_session(
        narrative={},
        error="模型输出异常",
    )
    session.report_data["warnings"] = ["性能指标缺少基线"]
    report_page.session_state["probe_session"] = session
    report_page.session_state["probe_tools"] = LocalTools()

    report_page.run()

    assert not report_page.exception, [e.value for e in report_page.exception]
    assert any("尚未生成" in item.value for item in report_page.warning)
    assert any("模型输出异常" in item.value for item in report_page.error)
    html = _markdown(report_page)
    assert "需要优先补强的能力" in html


def test_report_page_degrades_when_export_renderer_fails(report_page: AppTest):
    report_page.session_state["probe_session"] = _report_session()
    report_page.session_state["probe_tools"] = _BrokenExportTools()

    report_page.run()

    assert not report_page.exception, [e.value for e in report_page.exception]
    assert any("报告导出暂不可用" in item.value for item in report_page.warning)
    assert not any("下载复盘报告" in button.label for button in report_page.download_button)


def test_report_page_hints_when_pdf_font_is_not_embedded(report_page: AppTest):
    report_page.session_state["probe_session"] = _report_session()
    report_page.session_state["probe_tools"] = _PlainPdfTools()

    report_page.run()

    assert not report_page.exception, [e.value for e in report_page.exception]
    assert any("未内嵌中文字体" in item.value for item in report_page.caption)
    assert any("下载复盘报告（PDF）" in button.label for button in report_page.download_button)


def test_render_error_button_clears_session(report_page: AppTest):
    report_page.session_state["probe_mode"] = "error"
    report_page.session_state["session"] = {"phase": "report"}
    report_page.run()

    assert any("导出失败" in item.value for item in report_page.error)
    [button] = [b for b in report_page.button if "返回重新开始" in b.label]
    button.click()
    report_page.run()

    assert "session" not in report_page.session_state


def test_progress_without_plan_shows_placeholder_caption():
    page = AppTest.from_string(INTERVIEW_PROBE_SCRIPT, default_timeout=TIMEOUT)
    page.session_state["probe_mode"] = "empty"
    page.run()

    assert not page.exception, [e.value for e in page.exception]
    assert any("正在准备面试计划" in item.value for item in page.caption)


def test_interview_body_stops_rendering_after_report_phase():
    page = AppTest.from_string(INTERVIEW_PROBE_SCRIPT, default_timeout=TIMEOUT)
    page.session_state["probe_mode"] = "report"
    page.run()

    assert not page.exception, [e.value for e in page.exception]
    assert not any("没有拿到下一题" in item.value for item in page.warning)


def test_render_analysis_is_a_no_op_without_data():
    page = AppTest.from_string(INTERVIEW_PROBE_SCRIPT, default_timeout=TIMEOUT)
    page.session_state["probe_mode"] = "analysis"
    page.run()

    assert not page.exception, [e.value for e in page.exception]
    assert not any("简历与岗位分析" in item.value for item in page.markdown)
