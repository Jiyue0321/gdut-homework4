"""前台界面：录入、面试进行中与题卡。

视觉按 `prototype/index.html` 重排，交互逻辑与原实现保持一致：
控件 key 与按钮文案是对外契约（集成测试依赖），改名会破坏回归。
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from agent import intent
from agent.state import AGENT_LABELS, Phase
from ui import components

UPLOAD_MB = 10

STEPS = ("录入简历与 JD", "模拟面试进行", "复盘报告")

SAMPLE_RESUME = """\
教育背景：广东工业大学 软件工程 本科 2022-2026，GPA 3.6/4.0
实习经历：某电商公司 后端开发实习 2025.07-2025.09
- 负责订单模块的重构，把下单接口 P99 从 800ms 降到 120ms
- 用 Redis 缓存热点商品，缓存命中率 92%
项目经历：校园二手交易平台（个人项目）
- 技术栈 Python + FastAPI + MySQL + Redis，日活 3000 人
- 自己设计了幂等下单方案，解决重复下单问题
技能：Python、FastAPI、MySQL、Redis、Docker
"""

SAMPLE_JD = """\
后端开发实习生
岗位职责：
1. 参与交易系统后端开发，负责接口设计与性能优化
2. 定位并解决线上问题，编写技术文档
任职要求：
1. 熟悉 Python 及常见 Web 框架
2. 理解关系型数据库与缓存的使用场景
3. 有较强的排查问题能力，能独立推进任务
4. 沟通顺畅，能与产品、前端协作
"""


def hero() -> None:
    st.markdown(
        components.view_head("模拟面试", "录入简历与 JD，完成三位 AI 面试官的提问，查看你的复盘报告。"),
        unsafe_allow_html=True,
    )


def _upload_text(
    *,
    label: str,
    file_key: str,
    target_key: str,
    extract,
    help_text: str,
) -> bool:
    """上传 PDF/TXT 后把文字回填到目标文本框；同一个文件只解析一次。"""
    uploaded = st.file_uploader(
        label,
        type=["pdf", "txt", "md"],
        key=file_key,
        help=help_text,
        max_upload_size=UPLOAD_MB,
        width="stretch",
    )
    if uploaded is None:
        st.session_state.pop(f"{file_key}_done", None)
        return False

    file_id = getattr(uploaded, "file_id", None) or f"{uploaded.name}:{uploaded.size}"
    if st.session_state.get(f"{file_key}_done") == file_id:
        return bool(st.session_state.get(f"{file_key}_error"))

    try:
        result = extract(uploaded.name, uploaded.getvalue())
    except ValueError as exc:
        st.session_state[f"{file_key}_done"] = file_id
        st.session_state[f"{file_key}_error"] = str(exc)
        st.error(f"{label}解析失败：{exc}")
        return True

    st.session_state[target_key] = result["text"]
    st.session_state[f"{file_key}_done"] = file_id
    st.session_state[f"{file_key}_error"] = ""
    st.success(f"已从 {uploaded.name} 导入 {result['chars']} 个字符，可在下方修改。")
    return False


def _text_field(
    *,
    key: str,
    label: str,
    height: int,
    placeholder: str,
    file_key: str,
    sample: str,
    sample_label: str,
    extract,
) -> str:
    """简历 / JD 共用的输入卡：上传 → 示例 → 正文 → 字数提示。"""
    if extract is not None:
        _upload_text(
            label=f"上传{label}文件",
            file_key=file_key,
            target_key=key,
            extract=extract,
            help_text=f"支持 PDF、TXT、Markdown，最大 {UPLOAD_MB} MB；解析后自动填入下方文本框。",
        )
    if st.button(sample_label, key=f"{key}_sample", width="stretch"):
        st.session_state[key] = sample
    value = st.text_area(label, key=key, height=height, placeholder=placeholder)
    st.markdown(
        f'<p class="ms-hint">{len(value or "")} 字 · 单个文件最多 {UPLOAD_MB} MB</p>',
        unsafe_allow_html=True,
    )
    return value or ""


def setup_form(
    industries: list[str] | None = None,
    extract=None,
) -> tuple[str, str, str, str] | None:
    """第 1 步：录入简历、JD、岗位名与行业。返回 (简历, JD, 岗位, 行业) 或 None。"""
    st.markdown(components.steps(STEPS, 1), unsafe_allow_html=True)

    left, right = st.columns(2, gap="medium")
    with left, components.card("resume"):
        st.markdown(components.h2("个人简历"), unsafe_allow_html=True)
        resume_text = _text_field(
            key="resume_text",
            label="简历正文",
            height=300,
            placeholder="把简历复制粘贴到这里，或上传 PDF 自动导入，建议保留项目经历里的数字。",
            file_key="resume_pdf",
            sample=SAMPLE_RESUME,
            sample_label="填入示例简历",
            extract=extract,
        )

    with right, components.card("jd"):
        st.markdown(components.h2("目标岗位"), unsafe_allow_html=True)
        jd_text = _text_field(
            key="jd_text",
            label="岗位 JD",
            height=300,
            placeholder="把目标岗位的 JD 粘贴到这里，或上传 PDF 自动导入。",
            file_key="jd_pdf",
            sample=SAMPLE_JD,
            sample_label="填入示例 JD",
            extract=extract,
        )
        role_col, industry_col = st.columns([2, 1], gap="small")
        with role_col:
            role_title = st.text_input(
                "岗位名称", key="role_title", placeholder="例如：后端开发实习生"
            )
        with industry_col:
            options = [
                "自动",
                *[name for name in (industries or []) if name != "通用"],
                "通用",
            ]
            industry = st.selectbox(
                "目标行业",
                options,
                key="industry",
                help="选「自动」会按 JD 关键词判断；行业决定面试官参考的题库题目。",
            )

    ready = bool(resume_text.strip() and jd_text.strip())
    if not ready:
        st.info("填写简历和 JD 后即可开始面试。")
        return None

    with components.card("start", flat=True):
        status, action = st.columns([3, 1], vertical_alignment="center")
        status.markdown(
            '<div class="ms-green" style="font-weight:700">信息已就绪，可以开始面试</div>'
            '<div class="ms-hint">开始后，简历、JD 和作答会用于模型分析。</div>',
            unsafe_allow_html=True,
        )
        if action.button("开始面试", type="primary", width="stretch"):
            return resume_text, jd_text, role_title.strip() or "目标岗位", industry
    return None


def radar_chart(radar: list[dict[str, Any]], measured: dict[str, float] | None = None):
    """能力雷达：JD 要求 vs 简历自评 vs 面试实测三条线。"""
    import plotly.graph_objects as go

    if not radar:
        return None
    names = [row["competency"] for row in radar]
    required = [row["required"] for row in radar]
    resume = [row["resume"] for row in radar]

    figure = go.Figure()
    figure.add_trace(
        go.Scatterpolar(
            r=required, theta=names, fill="toself", name="岗位要求",
            line={"color": "#D9A441"}, opacity=0.35,
        )
    )
    figure.add_trace(
        go.Scatterpolar(
            r=resume, theta=names, fill="toself", name="简历评估",
            line={"color": "#2E5EAA"}, opacity=0.35,
        )
    )
    if measured:
        figure.add_trace(
            go.Scatterpolar(
                r=[measured.get(name, 0) for name in names],
                theta=names,
                fill="toself",
                name="面试实测",
                line={"color": "#3B8C6E"},
                opacity=0.5,
            )
        )
    figure.update_layout(
        polar={"radialaxis": {"visible": True, "range": [0, 5]}},
        showlegend=True,
        margin={"l": 30, "r": 30, "t": 30, "b": 30},
        height=380,
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#5A6472", "size": 12},
        legend={"orientation": "h", "y": -0.12},
    )
    return figure


def progress(session) -> None:
    total = len(session.plan.slots) if session.plan else 0
    done = min(session.slot_index, total)
    ratio = done / total if total else 0.0
    st.markdown(components.progress(ratio), unsafe_allow_html=True)
    st.caption(f"面试进度 {done} / {total} 题" if total else "正在准备面试计划…")


def _step_transcript_page(delta: int) -> None:
    total = int(st.session_state.get("transcript_total", 1))
    page = int(st.session_state.get("transcript_page", total - 1)) + delta
    st.session_state["transcript_page"] = min(max(page, 0), max(total - 1, 0))


def render_transcript(session) -> None:
    """已答题目按原型样式回放：一次一题，可翻页查看，默认停在最新一题。"""
    turns = session.turns
    if not turns:
        st.markdown(components.hint("暂无作答记录。"), unsafe_allow_html=True)
        return

    total = len(turns)
    # 新答完一题（turns 变长）时自动跳到最新一题；手动翻页则保持当前页。
    if st.session_state.get("transcript_total") != total:
        st.session_state["transcript_page"] = total - 1
        st.session_state["transcript_total"] = total
    page = int(st.session_state.get("transcript_page", total - 1))
    page = min(max(page, 0), total - 1)

    left, middle, right = st.columns([1, 2, 1], vertical_alignment="center")
    with left:
        st.button(
            "上一题",
            key="transcript_prev",
            disabled=page <= 0,
            on_click=_step_transcript_page,
            args=(-1,),
            width="stretch",
        )
    with right:
        st.button(
            "下一题",
            key="transcript_next",
            disabled=page >= total - 1,
            on_click=_step_transcript_page,
            args=(1,),
            width="stretch",
        )

    with middle:
        latest = "（最新）" if page == total - 1 else ""
        st.markdown(
            f'<div class="ms-hint" style="text-align:center">'
            f"第 {page + 1} / {total} 题{latest}</div>",
            unsafe_allow_html=True,
        )

    turn = turns[page]
    st.markdown(
        components.turn_card(
            turn,
            session._competency_of(turn),
            AGENT_LABELS.get(turn.agent, turn.agent),
        ),
        unsafe_allow_html=True,
    )


def interview_body(session, on_render=None) -> str | None:
    """面试进行中的主体界面。返回本轮提交的回答（若有）。

    ``on_render`` 在用户开始作答前触发，用来预热下一题（出题不依赖本轮回答，
    因此可以在用户读题、打字的这段时间里先算好）。
    """
    question = session.current_question
    total = len(session.plan.slots) if session.plan else 0
    done = min(session.slot_index, total)
    label = f"第 {session.slot_index + 1} / {total} 题" if question else f"已答 {done} / {total} 题"

    st.markdown(components.steps(STEPS, 2), unsafe_allow_html=True)
    with components.card("progress", flat=True):
        head, meta = st.columns([1, 1], vertical_alignment="center")
        head.markdown(
            f'<strong>面试进度</strong> <span class="ms-hint">{label}</span>',
            unsafe_allow_html=True,
        )
        meta.markdown(
            f'<div style="text-align:right">{components.pill(session.industry or "通用", "ok")}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(components.progress(done / total if total else 0.0), unsafe_allow_html=True)

    with components.card("transcript"):
        st.markdown(components.h2("已答轮次"), unsafe_allow_html=True)
        render_transcript(session)

    if session.phase in {Phase.REPORT, Phase.DONE}:
        return None

    if question is None:
        st.warning("面试官没有拿到下一题，可能是网络或模型暂时不可用。")
        if session.error:
            st.error(session.error)
        return None

    if on_render is not None:
        on_render(session)

    with components.card("question"):
        st.markdown(
            components.qcard(
                agent=session.current_agent,
                agent_label=AGENT_LABELS.get(session.current_agent, session.current_agent),
                competency=question.competency,
                question=question.text,
                is_followup=session.followup_used,
                criteria=question.rubric.criteria,
                good_looks_like=question.rubric.good_looks_like,
            ),
            unsafe_allow_html=True,
        )
        if session.error:
            st.error(session.error)
        with st.form(key=f"answer_{len(session.turns)}", clear_on_submit=True):
            answer = st.text_area(
                "你的回答",
                key=f"answer_input_{len(session.turns)}",
                height=130,
                placeholder="建议用 STAR 结构：背景 → 任务 → 行动 → 结果",
            )
            submit = st.form_submit_button("提交回答", type="primary", width="stretch")
        st.markdown(
            components.hint("至少 8 个字；追问沿用当前题号。"),
            unsafe_allow_html=True,
        )
    if submit:
        verdict = intent.check_answer(answer, min_chars=intent.MIN_ANSWER_CHARS)
        if not verdict.valid:
            st.warning(verdict.message)
            return None
        return answer.strip()
    return None


def render_analysis(session) -> None:
    """简历摘要与岗位能力缺口，面试进行中折叠展示。"""
    if not (session.profile or session.gaps):
        return
    with components.card("analysis"):
        st.markdown(components.h2("简历与岗位分析"), unsafe_allow_html=True)
        if session.profile:
            with st.expander("查看简历摘要与改进线索"):
                st.write(session.profile.summary)
                for item in [*session.profile.highlights, *session.profile.concerns]:
                    st.markdown(f"- {item}")
        if session.gaps:
            with st.expander("查看岗位能力缺口"):
                for gap in session.gaps:
                    st.markdown(
                        f"- {gap['competency']} · 差距 {gap['gap']} 分 · 优先级 {gap['priority']}"
                    )
