"""复盘报告页：总分、雷达、交叉拷问、改进建议与导出。

结论与导出是确定性结果；文字结论由模型生成，失败时可单独重试。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import streamlit as st

from agent.state import AGENT_LABELS
from ui import components
from ui.interview import radar_chart

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def build_export_name(session, *, today: datetime | None = None) -> str:
    """导出文件名：面面俱到_岗位_复盘报告_日期。

    岗位名来自用户输入，可能带 / : 等 Windows 非法字符，统一清洗；
    清洗后为空时回退「目标岗位」。
    """
    role = _INVALID_FILENAME_CHARS.sub("", session.role_title or "")
    role = re.sub(r"\s+", " ", role).strip(" .")
    role = role[:20].strip(" .") or "目标岗位"
    stamp = (today or datetime.now()).strftime("%Y%m%d")
    return f"面面俱到_{role}_复盘报告_{stamp}"


def render_report(session, tools, *, export_name: str | None = None) -> None:
    data = session.report_data
    st.markdown(components.steps(("录入简历与 JD", "模拟面试进行", "复盘报告"), 3), unsafe_allow_html=True)
    st.subheader("面试复盘报告")

    col1, col2, col3 = st.columns(3, gap="medium")
    col1.metric("加权总分", f"{data.get('overall_score', 0)} / 5")
    col2.metric("作答轮次", f"{len(session.turns)} 题", help="含追问")
    col3.metric("面试结论", data.get("verdict", ""))
    if session.industry and session.industry != "通用":
        st.caption(f"目标行业：{session.industry}（面试官参考了该行业的题库题目）")

    measured = {name: float(v) for name, v in (data.get("dimensions") or {}).items()}
    figure = radar_chart(session.radar, measured)
    if figure is not None:
        with components.card("radar"):
            st.markdown(components.h2("能力缺口雷达"), unsafe_allow_html=True)
            st.plotly_chart(figure, width="stretch")
            st.caption("三条线分别为岗位要求、简历评估与面试实测；实测线明显低于要求的能力就是下一步要补的。")

    if session.cross_exam:
        render_cross_exam(session.cross_exam)

    narrative = session.narrative or {}
    if narrative:
        _render_narrative(narrative)
    else:
        st.warning("复盘文字结论尚未生成（模型超时或输出异常）。上面的评分与雷达图是确定性结果，可放心查看。")
        if session.error:
            st.error(session.error)
        st.caption("点击下方按钮可重试生成文字结论，无需重开面试。")

    warnings = data.get("warnings") or []
    if warnings:
        with components.card("warnings"):
            st.markdown(components.h2("需要优先补强的能力"), unsafe_allow_html=True)
            for warning in warnings:
                st.warning(warning)

    _render_export(session, tools, export_name or build_export_name(session))


def _render_narrative(narrative: dict[str, Any]) -> None:
    left, right = st.columns(2, gap="medium")
    with left, components.card("strengths"):
        st.markdown(components.h2("你的优势"), unsafe_allow_html=True)
        for item in narrative.get("strengths", []):
            st.markdown(f"- {item}")
        st.markdown(components.h2("待改进"), unsafe_allow_html=True)
        for item in narrative.get("improvements", []):
            st.markdown(f"- {item}")
    with right, components.card("actions"):
        st.markdown(components.h2("行动清单"), unsafe_allow_html=True)
        for index, item in enumerate(narrative.get("action_plan", []), start=1):
            st.markdown(f"{index}. {item}")

    sample = narrative.get("sample_answer")
    if sample:
        with components.card("sample"):
            st.markdown(components.h2("参考答案示范"), unsafe_allow_html=True)
            st.info(sample)


def render_cross_exam(cross_exam) -> None:
    with components.card("cross"):
        st.markdown(components.h2("交叉拷问"), unsafe_allow_html=True)
        st.caption("三位面试官针对这道题独立打分：" + cross_exam.question)
        rows = [
            (
                components.agent_pill(agent) + " " + AGENT_LABELS.get(agent, agent),
                f"{score.overall} / 5",
                score.comment,
            )
            for agent, score in cross_exam.scores.items()
        ]
        rows.append(
            ("<strong>综合中位数</strong>", f"<strong>{cross_exam.merged.overall} / 5</strong>", cross_exam.merged.comment)
        )
        st.markdown(components.table(["视角", "得分", "评语"], rows), unsafe_allow_html=True)


def _render_export(session, tools, base_name: str) -> None:
    try:
        markdown = tools.render_report_md(session.report_data)
        pdf = tools.render_report_pdf(session.report_data)
    except Exception as exc:
        st.warning(f"报告导出暂不可用：{str(exc)[:120]}")
        return
    with components.card("export"):
        st.markdown(components.h2("导出报告"), unsafe_allow_html=True)
        left, right = st.columns(2, gap="medium")
        left.download_button(
            "下载复盘报告（Markdown）",
            data=markdown.encode("utf-8"),
            file_name=f"{base_name}.md",
            mime="text/markdown",
            width="stretch",
        )
        right.download_button(
            "下载复盘报告（PDF）",
            data=pdf,
            file_name=f"{base_name}.pdf",
            mime="application/pdf",
            width="stretch",
        )
        if not _pdf_font_embedded(pdf):
            st.caption(
                "提示：本次 PDF 未内嵌中文字体，部分阅读器可能显示方块。"
                "可改用 Markdown 版本，或联系部署者检查 `assets/fonts` 是否存在。"
            )
        with st.expander("在页面上查看完整报告"):
            st.markdown(markdown)


def _pdf_font_embedded(pdf: bytes) -> bool:
    """TrueType 内嵌会在文件里留下 FontFile2 流；只有 CID 回退时才没有。"""
    return b"/FontFile2" in pdf


def render_error(message: str) -> None:
    st.error(message)
    if st.button("返回重新开始", width="stretch"):
        st.session_state.pop("session", None)
        st.rerun()
