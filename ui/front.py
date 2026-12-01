"""前台应用：录入 → 面试 → 复盘 的状态流转。

原来这段逻辑写在 `app.py` 的 `main()` 里；路由化之后入口只负责选页，
流程收进这里，便于单独测试与复用。
"""

from __future__ import annotations

import streamlit as st

from agent import config as agent_config
from agent import llm as agent_llm
from agent import tools as agent_tools
from agent.orchestrator import InterviewConfig, Orchestrator
from agent.state import Phase
from agent.telemetry import CountingChat, InstrumentedTools, get_recorder
from ui import interview, report, shell


def _get_context():
    """配置与依赖只在需要时构造，避免首屏就因缺 Key 报错。"""
    config = agent_config.load_config()
    if not config.configured:
        st.error(
            "未配置大模型 API Key。请在 `.env` 中把 `OPENAI_API_KEY` 换成真实 Key"
            "（示例文件里的 `sk-你的deepseek密钥` 是占位符），保存后刷新页面。"
        )
        st.stop()
    try:
        client = agent_llm.LLMClient(config)
        tools = agent_tools.open_tools(config)
    except agent_llm.LLMError as exc:
        st.error(str(exc))
        st.stop()
    return client, tools, config


def _instrumented(client, tools):
    """包一层观测：只记录调用次数与耗时，不改变任何行为。"""
    recorder = get_recorder(st)
    return CountingChat(client, recorder), InstrumentedTools(tools, recorder)


def _new_interview(
    client, tools, resume_text: str, jd_text: str, role_title: str, industry: str
):
    orchestrator = Orchestrator(client, tools, InterviewConfig(industry=industry))
    with st.spinner("面试官正在阅读你的简历与岗位要求…"):
        session = orchestrator.start(resume_text, jd_text, role_title)
    if session.error:
        st.error(session.error)
        return None
    st.session_state.session = session
    st.session_state.orchestrator = orchestrator
    return session


def _industries() -> list[str]:
    """录入页需要行业下拉项；取不到时退化为「自动/通用」，不阻塞填表。"""
    cached = st.session_state.get("industries")
    if cached is not None:
        return cached
    try:
        config = agent_config.load_config()
        names = (
            agent_tools.open_tools(config).list_industries() if config.configured else []
        )
    except Exception:
        names = []
    st.session_state.industries = names
    return names


def _extractor():
    """上传文件解析器；工具不可用时返回 None，页面不显示上传入口。"""
    try:
        config = agent_config.load_config()
        if not config.configured:
            return None
        tools = agent_tools.open_tools(config)
        return tools.extract_document
    except Exception:
        return None


def render() -> None:
    shell.topbar("front")
    interview.hero()

    session = st.session_state.get("session")
    if session is None:
        inputs = interview.setup_form(_industries(), extract=_extractor())
        if inputs:
            client, tools, _ = _get_context()
            client, tools = _instrumented(client, tools)
            _new_interview(client, tools, *inputs)
            st.rerun()
        return

    orchestrator: Orchestrator = st.session_state.orchestrator
    _, tools, _ = _get_context()
    tools = InstrumentedTools(tools, get_recorder(st))

    if session.phase in {Phase.REPORT, Phase.DONE}:
        report.render_report(session, tools)
        if not session.narrative and st.button("重新生成复盘结论", width="stretch"):
            with st.spinner("正在重新生成复盘结论…"):
                session = orchestrator.retry(session)
            st.session_state.session = session
            st.rerun()
        if st.button("再面一次", width="stretch"):
            st.session_state.pop("session", None)
            st.session_state.pop("orchestrator", None)
            st.rerun()
        return

    answer = interview.interview_body(
        session, on_render=orchestrator.prefetch_next_question
    )
    interview.render_analysis(session)
    if answer:
        with st.spinner("面试官正在看你的回答…"):
            session = orchestrator.answer(session, answer)
        st.session_state.session = session
        if session.error:
            st.error(session.error)
        st.rerun()

    if session.current_question is None and session.error:
        if st.button("重试当前步骤", width="stretch"):
            with st.spinner("正在重试…"):
                session = orchestrator.retry(session)
            st.session_state.session = session
            st.rerun()
