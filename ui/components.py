"""纯 HTML 组件：把原型的卡片、步骤条、徽标、表格等片段拼成字符串。

这里不调用任何 Streamlit 控件，只负责生成 HTML；调用方统一用
`st.markdown(..., unsafe_allow_html=True)` 渲染，样式来自 `ui/theme.py`。
分开写的好处是这些函数可以在单元测试里直接断言字符串。
"""

from __future__ import annotations

from contextlib import contextmanager
from html import escape
from typing import Any, Iterable, Sequence

import streamlit as st

AGENT_PILL = {"hr": "hr", "tech": "tech", "pressure": "pressure"}


@contextmanager
def card(key: str, *, flat: bool = False):
    """白色圆角卡片。`key` 会变成 DOM 上的 `st-key-card_<key>`，由 CSS 命中。"""
    with st.container(key=f"{'flat' if flat else 'card'}_{key}"):
        yield


def view_head(title: str, subtitle: str = "") -> str:
    sub = f'<p class="ms-sub">{escape(subtitle)}</p>' if subtitle else ""
    return f'<div class="ms-h1">{escape(title)}</div>{sub}'


def section(title: str, extra: str = "") -> str:
    return f'<div class="ms-section">{escape(title)}{extra}</div>'


def h2(title: str) -> str:
    return f'<div class="ms-h2">{escape(title)}</div>'


def steps(labels: Sequence[str], active: int) -> str:
    """步骤条：`active` 从 1 开始，已完成的高亮为绿色。"""
    items = []
    for index, label in enumerate(labels, start=1):
        state = "active" if index == active else ("done" if index < active else "")
        items.append(
            f'<li class="{state}"><span class="n">{index}</span>{escape(label)}</li>'
        )
    return f'<ol class="ms-steps">{"".join(items)}</ol>'


def progress(value: float) -> str:
    ratio = max(0.0, min(1.0, value)) * 100
    return f'<div class="ms-progress"><span style="width:{ratio:.1f}%"></span></div>'


def pill(text: str, kind: str = "gray") -> str:
    return f'<span class="ms-pill {kind}">{escape(text)}</span>'


def agent_pill(agent: str) -> str:
    return pill(agent, AGENT_PILL.get(agent, "gray"))


def stat(value: Any, label: str, detail: str = "", *, small: bool = False, green: bool = False) -> str:
    value_cls = "v" + (" sm" if small else "") + (" green" if green else "")
    tone = " warn" if "占位" in detail else ""
    tail = f'<div class="d{tone}">{escape(detail)}</div>' if detail else ""
    return (
        f'<div class="ms-stat"><div class="{value_cls}">{escape(str(value))}</div>'
        f'<div class="k">{escape(label)}</div>{tail}</div>'
    )


def stat_grid(items: Iterable[tuple[Any, str, str]], columns: int = 4, *, small: bool = False) -> str:
    cells = "".join(stat(value, label, detail, small=small) for value, label, detail in items)
    cls = "ms-grid2" if columns == 2 else "ms-grid4"
    return f'<div class="{cls}">{cells}</div>'


def table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    head = "".join(f"<th>{escape(str(h))}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    return (
        '<div class="ms-table-wrap"><table class="ms-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def note(text: str) -> str:
    return f'<div class="ms-note">{text}</div>'


def banner(text: str) -> str:
    return f'<div class="ms-banner">{text}</div>'


def alert(text: str) -> str:
    return f'<div class="ms-alert">{escape(text)}</div>'


def hint(text: str) -> str:
    return f'<p class="ms-hint">{escape(text)}</p>'


def flow(nodes: Sequence[tuple[str, str]]) -> str:
    items = "".join(
        f'<li class="node">{escape(name)}<small>{escape(detail)}</small></li>'
        for name, detail in nodes
    )
    return f'<ol class="ms-flow">{items}</ol>'


def qcard(
    *,
    agent: str,
    agent_label: str,
    competency: str,
    question: str,
    is_followup: bool,
    criteria: Sequence[str],
    good_looks_like: str,
) -> str:
    """题卡：面试官徽标 + 追问标记 + 题面 + 可折叠的评分要点。"""
    follow = '<span class="ms-pill warn">追问</span>' if is_followup else ""
    bullets = "".join(f"<li>{escape(item)}</li>" for item in criteria)
    return (
        '<div class="ms-qcard">'
        f'<div class="ms-row" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">'
        f"{agent_pill(agent)}<span class=\"ms-hint\">{escape(agent_label)}</span>{follow}"
        f'<span class="ms-hint">考察能力 · {escape(competency)}</span></div>'
        f'<div class="ms-question">{escape(question)}</div>'
        "<details><summary>本题考察什么</summary>"
        f'<ul class="ms-clean" style="margin:6px 0;padding-left:20px">{bullets}</ul>'
        f'<p class="ms-hint">优秀回答：{escape(good_looks_like)}</p>'
        "</details></div>"
    )


def turn_card(turn: Any, competency: str, agent_label: str) -> str:
    """已答轮次：一行摘要 + 折叠的作答、评分维度与依据。"""
    score = turn.score
    dims = "".join(
        f"<li>{escape(str(name))} · {value} / 5</li>" for name, value in (score.dimensions or {}).items()
    )
    follow = " · 追问" if turn.is_followup else ""
    return (
        '<article class="ms-turn">'
        '<div class="ms-row">'
        f"{agent_pill(turn.agent)}"
        f'<span class="ms-hint">第 {turn.slot_index + 1} 题{follow}</span>'
        '<span class="ms-spacer"></span>'
        f"<strong>{score.overall} / 5</strong></div>"
        f"<p>{escape(turn.question)}</p>"
        "<details><summary>查看作答、评分依据与评语</summary>"
        f'<p class="ms-answer"><strong>回答</strong> {escape(turn.answer)}</p>'
        f'<p class="ms-answer"><strong>考察能力</strong> {escape(competency)}</p>'
        f'<ul class="ms-clean" style="margin:6px 0;padding-left:20px">{dims}</ul>'
        f'<p class="ms-answer"><strong>评分依据</strong> {escape(score.evidence or "未摘录")}</p>'
        f'<p class="ms-answer"><strong>评语</strong> {escape(score.comment or "")}</p>'
        "</details></article>"
    )
