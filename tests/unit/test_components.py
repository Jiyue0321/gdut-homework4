"""纯 HTML 组件的单元测试：不启动 Streamlit，直接断言字符串。

这些组件是视觉层的地基，改样式时先看这里的断言是否符合预期。
"""

from __future__ import annotations

from types import SimpleNamespace

from ui import components


def test_steps_marks_active_and_done():
    html = components.steps(("录入", "面试", "复盘"), 2)
    assert html.count("<li") == 3
    assert "active" in html.split("<li")[2]
    assert "done" in html.split("<li")[1]


def test_pill_uses_agent_colour():
    assert 'class="ms-pill hr"' in components.agent_pill("hr")
    assert 'class="ms-pill pressure"' in components.agent_pill("pressure")
    assert 'class="ms-pill gray"' in components.agent_pill("unknown")


def test_stat_marks_placeholder_detail():
    html = components.stat("98", "题库参考题", "占位 · 待 V2.2")
    assert ">98<" in html
    assert 'class="d warn"' in html
    assert ">98<" in html and "题库参考题" in html


def test_stat_grid_picks_column_class():
    assert "ms-grid4" in components.stat_grid([(1, "a", "")], 4)
    assert "ms-grid2" in components.stat_grid([(1, "a", "")], 2)


def test_table_keeps_cell_html_but_escapes_headers():
    html = components.table(["题号", "<b>"], [("<b>hr-01</b>", "x")])
    assert "<b>hr-01</b>" in html  # 单元格允许调用方预先转义好的 HTML
    assert "&lt;b&gt;" in html  # 表头统一转义


def test_progress_clamps_out_of_range_values():
    assert "width:100.0%" in components.progress(1.8)
    assert "width:0.0%" in components.progress(-1)


def test_alert_escapes_model_output():
    html = components.alert('<script>alert("x")</script>')
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_qcard_shows_followup_and_criteria():
    html = components.qcard(
        agent="tech",
        agent_label="技术面试官",
        competency="系统设计",
        question="如何设计幂等下单？",
        is_followup=True,
        criteria=["唯一索引", "重试策略"],
        good_looks_like="先讲冲突场景，再给方案。",
    )
    assert "追问" in html
    assert "系统设计" in html
    assert "唯一索引" in html


def test_turn_card_renders_score_and_dimensions():
    turn = SimpleNamespace(
        agent="hr",
        slot_index=0,
        is_followup=False,
        question="请自我介绍",
        answer="我是……",
        score=SimpleNamespace(
            overall=4, dimensions={"表达": 4}, evidence="有数据", comment="结构清晰"
        ),
    )
    html = components.turn_card(turn, "岗位动机", "HR 面试官")
    assert "4 / 5" in html
    assert "表达 · 4 / 5" in html
    assert "结构清晰" in html


def test_section_and_note_render_markup():
    assert components.section("标题", "<span>x</span>") == (
        '<div class="ms-section">标题<span>x</span></div>'
    )
    assert components.note("暂无记录") == '<div class="ms-note">暂无记录</div>'
