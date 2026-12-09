"""只读后台页面，按设计原型 `prototype/index.html` 的视觉重做。

- 顶部四个标签切换，统计卡、表格、开关、深色日志控制台都用原型配色
- **真实数据优先**：题库、配置、本次会话的调用记录全部来自系统
- **持久化相关一律占位**：会话数、趋势、使用次数等标「占位 · 待 V2.2」，
  不编造接口，也不假装能写
"""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path
from typing import Any

import streamlit as st

from agent import prompts
from agent.config import PROVIDERS, load_config
from agent.llm import (
    DEFAULT_FREQUENCY_PENALTY,
    DEFAULT_MAX_TOKENS,
    DEFAULT_PRESENCE_PENALTY,
    DEFAULT_TEMPERATURE,
)
from agent.orchestrator import InterviewConfig
from agent.state import AGENT_LABELS, Phase
from agent.store import Store, build_store
from agent.telemetry import get_recorder
from mcp_server import rubric
from mcp_server.question_bank import (
    INDUSTRY_KEYWORDS,
    competencies_in_bank,
    industries_in_bank,
    load_bank,
)
from ui import components, shell


AGENT_SHORT = {"hr": "HR", "tech": "技术", "pressure": "压力"}

PROMPT_NAMES = (
    "RESUME_ANALYST",
    "JD_ANALYST",
    "INTERVIEWER_CONTEXT",
    "INTERVIEWER_SCORE_RULES",
    "INTERVIEWER_QUESTION_RULES",
    "CROSS_EXAM",
    "EVALUATOR",
    "REPORT_WRITER",
)

TABS = (
    ("overview", "数据概览"),
    ("bank", "题库管理"),
    ("config", "系统配置"),
    ("logs", "运行日志"),
)



def render() -> None:
    shell.topbar("admin")
    st.markdown(
        components.view_head("后台管理", "查看本场真实数据、项目题库、模型配置与调用日志。")
        + '<div style="margin-top:6px">'
        + components.pill("数据占位版", "warn")
        + components.pill("只读", "gray")
        + "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        components.banner(
            "<b>真实数据与占位数据的边界</b>：题库统计、系统配置、本次会话的调用记录与"
            "<b>最近面试记录</b>均来自系统真实数据，只读不可改；<b>跨会话汇总指标</b>"
            "（趋势、平均分、使用次数）仍以占位形式展示并标注「占位 · 待 V2.2」。"
        ),
        unsafe_allow_html=True,
    )

    tab = _nav()
    {
        "overview": render_overview,
        "bank": render_bank,
        "config": render_config,
        "logs": render_logs,
    }[tab]()


def _nav() -> str:
    """顶部四个标签；用按钮实现，便于测试直接点 `nav_<tab>`。"""
    if "admin_tab" not in st.session_state:
        st.session_state.admin_tab = "overview"
    with st.container(key="admin_tabs"):
        columns = st.columns(len(TABS), gap="small")
        for column, (key, label) in zip(columns, TABS):
            active = st.session_state.admin_tab == key
            if column.button(
                label,
                key=f"nav_{key}",
                type="primary" if active else "secondary",
                width="stretch",
            ):
                st.session_state.admin_tab = key
                st.rerun()
    return st.session_state.admin_tab


# ---------------------------------------------------------------- 数据概览


def render_overview() -> None:
    bank = list(load_bank())
    session = st.session_state.get("session")
    recorder = get_recorder(st)
    summary = recorder.summary()

    st.markdown('<div class="ms-h1">数据概览</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ms-sub">上方为全站静态数据的真实统计；跨会话指标为占位，'
        "本次会话指标实时计算。</p>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="ms-grid4">'
        + _stat(str(len(bank)), "题库参考题", f"覆盖 {len(industries_in_bank())} 个行业")
        + _stat(str(len(industries_in_bank())), "行业标签", "通用 + 8 个行业")
        + _stat(str(InterviewConfig().max_questions), "默认题量", "可配置 3–N")
        + _stat(str(_tool_count()), "确定性工具", "MCP 服务注册")
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="ms-section">本次会话（真实数据）</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="ms-grid4">'
        + _stat(str(len(session.turns)) if session else "0", "已答轮次", "来自当前面试")
        + _stat(_phase_label(session.phase) if session else "未开始", "当前阶段", _kind="sm")
        + _stat(str(summary["llm_calls"]), "模型调用", "当前浏览器会话")
        + _stat(str(summary["tool_calls"]), "工具调用", f"平均 {summary['tool_avg_ms']} ms")
        + "</div>",
        unsafe_allow_html=True,
    )

    if session:
        data = session.report_data or {}
        left, right = st.columns(2)
        with left:
            st.markdown('<div class="ms-section">得分</div>', unsafe_allow_html=True)
            rows = []
            if session.turns:
                partial = _aggregate(session.turn_records(), session.weights())
                rows.append(("当前加权总分（按已答题实时聚合）", f"{partial['overall_score']} / 5"))
            if data:
                rows.append(("最终总分", f"{data.get('overall_score', '-')} / 5"))
                rows.append(("结论", str(data.get("verdict", "-"))))
            rows += [
                ("目标岗位", session.role_title or "（未填）"),
                ("目标行业", session.industry or "通用"),
                ("计划题数", str(len(session.plan.slots) if session.plan else 0)),
                ("追问已用", "是" if session.followup_used else "否"),
            ]
            st.markdown(_table(["项", "值"], rows), unsafe_allow_html=True)
        with right:
            st.markdown('<div class="ms-section">能力维度实测</div>', unsafe_allow_html=True)
            dims = data.get("dimensions") or {}
            if dims:
                st.markdown(
                    _table(
                        ["能力", "得分", "等级"],
                        [(k, str(v), _level(float(v))) for k, v in dims.items()],
                    ),
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="ms-note">面试结束后这里显示各能力维度的实测得分。</div>',
                    unsafe_allow_html=True,
                )
            st.markdown('<div class="ms-section">逐题得分</div>', unsafe_allow_html=True)
            if session.turns:
                st.markdown(
                    _table(
                        ["题号", "面试官", "考察能力", "得分", "追问"],
                        [
                            (
                                str(i + 1),
                                AGENT_LABELS.get(t.agent, t.agent),
                                session._competency_of(t),
                                str(t.score.overall),
                                "是" if t.is_followup else "",
                            )
                            for i, t in enumerate(session.turns)
                        ],
                    ),
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    '<div class="ms-note">尚无作答记录。</div>', unsafe_allow_html=True
                )
    else:
        st.markdown(
            '<div class="ms-note">还没有进行中的面试。回到主站开始一次面试，'
            "「本次会话」的指标就会变成真实数据。</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="ms-section">最近面试记录</div>',
        unsafe_allow_html=True,
    )
    _render_history()
    _render_pending_table()


def _store() -> Store:
    """复用与前台面试相同的存储实例，避免每次渲染都重建 Turso 客户端。"""
    repo = st.session_state.get("store")
    if repo is None:
        repo = build_store()
        st.session_state.store = repo
    return repo


def _render_history() -> None:
    repo = _store()
    try:
        rows = repo.history(10)
    except Exception:  # noqa: BLE001 - 只读页面不能因存储故障白屏
        st.markdown(
            '<div class="ms-note">历史记录读取失败，请检查 Turso 配置。</div>',
            unsafe_allow_html=True,
        )
        return

    if repo.name == "none":
        st.markdown(
            '<div class="ms-note">当前<b>未配置持久化存储</b>，历史记录不会保存。'
            "在 Streamlit Secrets 配置 <code>TURSO_DATABASE_URL</code> 与 "
            "<code>TURSO_AUTH_TOKEN</code> 后重启应用即可。</div>",
            unsafe_allow_html=True,
        )
        return

    if not rows:
        st.markdown(
            '<div class="ms-note">还没有历史记录。在任意一端开始一场面试后，'
            "这里会显示最近 10 场。</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            _table(
                ["开始时间", "岗位", "行业", "进度", "总分", "结论", "阶段"],
                [
                    (
                        _short_time(item.get("created_at")),
                        item.get("role") or "未填写",
                        item.get("industry") or "通用",
                        f"{item.get('answered', 0)} / {item.get('total_questions', 0)}",
                        f"{item['overall_score']} / 5" if item.get("overall_score") is not None else "—",
                        item.get("verdict") or "—",
                        _phase_name(item.get("phase")),
                    )
                    for item in rows
                ],
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="ms-note">数据来自与前台共用的持久化存储；'
            "Streamlit 与 Vercel 两端的面试都会写进同一份历史。</div>",
            unsafe_allow_html=True,
        )
    st.button("刷新历史", key="history_refresh", width="stretch")


def _render_pending_table() -> None:
    st.markdown(
        '<div class="ms-section">跨会话汇总指标 <span class="ms-pill warn">占位</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        _table(
            ["指标", "状态", "依赖"],
            [
                ("会话总数", "占位 · 待 V2.2", "会话表聚合"),
                ("完成率", "占位 · 待 V2.2", "会话表 + phase 字段"),
                ("平均总分", "占位 · 待 V2.2", "会话表 + overall_score"),
                ("近 7 天趋势", "占位 · 待 V2.2", "会话表 + created_at"),
                ("AI 调用次数（跨会话）", "占位 · 待 V2.2", "会话表 + 调用计数落库"),
            ],
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="ms-note">原始会话已经落库，但面向后台的聚合接口尚未实现，'
        "因此汇总指标仍标注为占位。见 <code>docs/prototype-api.md</code> §5.2。</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- 题库管理


def render_bank() -> None:
    bank = list(load_bank())
    by_agent = {a: sum(1 for q in bank if q["agent"] == a) for a in AGENT_SHORT}

    st.markdown('<div class="ms-h1">题库管理</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ms-sub">全部为真实题库数据；筛选与导出可用，写入不开放。</p>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="ms-grid4">'
        + _stat(str(len(bank)), "题库参考题", f"覆盖 {len(industries_in_bank())} 个行业")
        + _stat(str(len(industries_in_bank())), "行业标签", "通用 + 8 个行业")
        + _stat(str(len(competencies_in_bank())), "能力标签", "competencies 字段")
        + _stat(
            " / ".join(str(by_agent[a]) for a in AGENT_SHORT), "角色分布", "HR / 技术 / 压力", _kind="sm"
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    f1, f2, f3, f4 = st.columns([1.3, 1.1, 2, 1])
    industry = f1.selectbox("行业", ["全部", *industries_in_bank()], key="f_industry")
    agent = f2.selectbox(
        "角色", ["全部", *AGENT_SHORT], key="f_agent", format_func=lambda v: AGENT_SHORT.get(v, v)
    )
    keyword = f3.text_input("搜索题目关键词 / 能力标签", key="f_keyword")
    with f4:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        st.button("新增题目", disabled=True, help="只读版不开放写入，改题库需提交仓库", width="stretch")

    rows = filter_bank(bank, industry, agent, keyword)
    st.markdown(
        f'<p class="ms-sub">当前显示 <b>{len(rows)}</b> / {len(bank)} 题'
        f'　<span class="ms-pill gray">只读</span></p>',
        unsafe_allow_html=True,
    )
    st.markdown(
        _table(
            ["题号", "行业", "角色", "题面", "能力标签"],
            [
                (
                    escape(q["id"]),
                    escape(q["industry"]),
                    escape(AGENT_SHORT.get(q["agent"], q["agent"])),
                    escape(q["text"]),
                    escape(" / ".join(q["competencies"])),
                )
                for q in rows
            ],
        )
        if rows
        else '<div class="ms-note">没有匹配的题目，请调整筛选条件。</div>',
        unsafe_allow_html=True,
    )

    st.download_button(
        "导出当前筛选结果（JSON）",
        data=json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="题库筛选结果.json",
        mime="application/json",
        disabled=not rows,
    )

    st.markdown('<div class="ms-section">题库暂缺的字段</div>', unsafe_allow_html=True)
    st.markdown(
        _table(
            ["字段", "状态", "计划"],
            [
                ("difficulty（难度）", "占位 · 需人工标注 98 题", "Beta 前不排期"),
                ("usage_count（使用次数）", "占位 · 待 V2.2", "需出题埋点 + 持久化"),
                ("status（启用 / 停用）", "占位 · 待 V2.2", "需落库后才能改"),
            ],
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="ms-note">题库当前只有 5 个字段：id / agent / industry / competencies / text。'
        "上表三项在三份原型截图里都有，但现有 JSON 里并不存在——这是设计与实现的已知差距。</div>",
        unsafe_allow_html=True,
    )


def filter_bank(
    bank: list[dict[str, Any]], industry: str, agent: str, keyword: str
) -> list[dict[str, Any]]:
    text = (keyword or "").strip()
    return [
        q
        for q in bank
        if (industry == "全部" or q["industry"] == industry)
        and (agent == "全部" or q["agent"] == agent)
        and (not text or text in q["text"] or any(text in c for c in q["competencies"]))
    ]


# ---------------------------------------------------------------- 系统配置


def render_config() -> None:
    config = load_config()
    defaults = InterviewConfig()

    st.markdown('<div class="ms-h1">系统配置</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ms-sub">全部为只读：显示当前生效值，不提供写入入口。'
        "改配置需修改 <code>.env</code> / Streamlit Secrets 后重启。</p>",
        unsafe_allow_html=True,
    )

    left, right = st.columns(2)
    with left:
        st.markdown('<div class="ms-section">大模型设置</div>', unsafe_allow_html=True)
        provider = _provider_of(config.base_url)
        st.selectbox(
            "大模型供应商",
            [*PROVIDERS, "自定义"],
            index=[*PROVIDERS, "自定义"].index(provider),
            disabled=True,
            key="cfg_provider",
        )
        st.text_input("模型", value=config.model, disabled=True, key="cfg_model")
        st.text_input("Endpoint", value=config.base_url, disabled=True, key="cfg_base")
        st.text_input(
            "API Key",
            value=mask_key(config.api_key) if config.configured else "未配置",
            disabled=True,
            key="cfg_key",
            help="永不回显真实 Key，只显示掩码与是否可用",
        )
        st.text_input("温度 temperature", value=str(DEFAULT_TEMPERATURE), disabled=True, key="cfg_temp")
        st.text_input("最大 Token", value=str(DEFAULT_MAX_TOKENS), disabled=True, key="cfg_tokens")

        st.markdown('<div class="ms-section">面试参数</div>', unsafe_allow_html=True)
        st.text_input("默认题量上限", value=str(defaults.max_questions), disabled=True, key="cfg_maxq")
        st.text_input(
            "每轮参考题数", value=str(defaults.bank_questions_per_slot), disabled=True, key="cfg_bankq"
        )
        st.selectbox("行业选择默认值", ["自动", "通用"], disabled=True, key="cfg_ind")

    with right:
        st.markdown('<div class="ms-section">功能开关（当前生效值）</div>', unsafe_allow_html=True)
        st.toggle(
            "允许自适应追问", value=defaults.allow_followups, disabled=True, key="tg_follow",
            help="每个考察点最多 1 次",
        )
        st.toggle(
            "开启交叉拷问", value=defaults.run_cross_exam, disabled=True, key="tg_cross",
            help="最弱一题三视角评分",
        )
        st.toggle(
            "使用 MCP 子进程", value=config.use_mcp, disabled=True, key="tg_mcp",
            help="关闭则进程内直调，等价实现",
        )
        st.toggle(
            "作答意图过滤", value=True, disabled=True, key="tg_intent",
            help="纯规则判定，零大模型调用",
        )

        st.markdown('<div class="ms-section">其他生成参数</div>', unsafe_allow_html=True)
        st.markdown(
            _table(
                ["参数", "值", "说明"],
                [
                    ("frequency_penalty", str(DEFAULT_FREQUENCY_PENALTY), "抑制重复措辞"),
                    ("presence_penalty", str(DEFAULT_PRESENCE_PENALTY), "鼓励引入新要点"),
                ],
            ),
            unsafe_allow_html=True,
        )

        st.markdown('<div class="ms-section">Prompt 模板</div>', unsafe_allow_html=True)
        choice = st.selectbox("选择模板", PROMPT_NAMES, key="prompt_pick")
        st.code(getattr(prompts, choice, ""), language="text")

    st.button("保存配置", disabled=True, width="stretch", help="只读版不提供写入")
    st.markdown(
        '<div class="ms-note">API Key 不入库、不写日志、不回显。'
        "原型的「修改密码」入口已在实现中取消——系统没有用户体系。</div>",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="ms-section">行业关键词</div>', unsafe_allow_html=True)
    st.markdown(
        _table(
            ["行业", "关键词数", "关键词"],
            [
                (escape(name), str(len(words)), escape("、".join(words)))
                for name, words in INDUSTRY_KEYWORDS.items()
            ],
        ),
        unsafe_allow_html=True,
    )
    st.caption("JD 自动识别行业的依据：命中关键词多者胜出，全不命中则为「通用」。")


def mask_key(key: str) -> str:
    if not key:
        return "未配置"
    if len(key) <= 8:
        return "sk-****"
    return f"{key[:3]}****{key[-4:]}"


def _provider_of(base_url: str) -> str:
    for name, preset in PROVIDERS.items():
        if preset["base_url"] == base_url:
            return name
    return "自定义"


# ---------------------------------------------------------------- 运行日志


def render_logs() -> None:
    recorder = get_recorder(st)
    summary = recorder.summary()

    st.markdown('<div class="ms-h1">运行日志</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ms-sub">记录当前浏览器会话中的模型调用与工具调用；会话关闭即清空，不落盘。</p>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="ms-grid4">'
        + _stat(str(len(recorder.events)), "记录条数", "本次会话")
        + _stat(str(summary["llm_calls"]), "模型调用", f"失败 {summary['llm_errors']} 次")
        + _stat(str(summary["tool_calls"]), "工具调用", f"{summary['unique_tools']} 种工具")
        + _stat(f"{summary['tool_avg_ms']} ms", "平均工具耗时", "仅统计工具", _kind="sm")
        + "</div>",
        unsafe_allow_html=True,
    )

    level = st.selectbox("按级别过滤", ["全部", "INFO", "ERROR"], key="log_level")
    st.markdown(_log_console(recorder, level), unsafe_allow_html=True)

    st.markdown(
        '<div class="ms-note">日志只包含工具名、模型结构与耗时，'
        "<b>不含 API Key、简历原文或任何用户身份信息</b>。</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="ms-section">落盘计划 <span class="ms-pill warn">占位</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        _table(
            ["项", "状态", "依赖"],
            [
                ("日志持久化", "占位 · 待 V2.2", "会话表 + 错误表"),
                ("跨会话检索", "占位 · 待 V2.2", "同上"),
                ("模型调用次数统计", "占位 · 待 V2.2", "调用计数需随会话落库"),
            ],
        ),
        unsafe_allow_html=True,
    )


def _log_console(recorder, level: str) -> str:
    events = [e for e in recorder.events if level == "全部" or e["level"] == level]
    if not events:
        return (
            '<div class="ms-log"><span class="wn">WARN</span>  暂无记录。'
            "回到主站开始一次面试，模型与工具调用会实时出现在这里。</div>"
        )
    lines = []
    for event in events:
        cls = {"INFO": "ok", "WARN": "wn", "ERROR": "er"}.get(event["level"], "ok")
        cost = f" ({event['duration_ms']}ms)" if event.get("duration_ms") else ""
        lines.append(
            f'<span class="t">[{event["time"]}]</span> '
            f'<span class="{cls}">{event["level"]}</span>  '
            f'{escape(event["message"])}{cost}'
        )
    return '<div class="ms-log">' + "<br>".join(lines) + "</div>"


# ---------------------------------------------------------------- 组件


def _stat(value: str, label: str, detail: str = "", *, _kind: str = "") -> str:
    return components.stat(value, label, detail, small=_kind == "sm")


def _table(headers: list[str], rows: list[tuple[Any, ...]]) -> str:
    return components.table(headers, rows)


def _tool_count() -> int:
    """数一下 MCP 服务实际注册了多少工具，避免文档与代码再次漂移。"""
    source = Path(__file__).resolve().parents[1] / "mcp_server" / "interview_server.py"
    try:
        return len(re.findall(r"^@mcp\.tool\(\)", source.read_text(encoding="utf-8"), re.M))
    except OSError:
        return 0


def _aggregate(turns: list[dict[str, Any]], weights: dict[str, float]) -> dict[str, Any]:
    averages = rubric.competency_averages(turns)
    total = rubric.weighted_total(averages, weights)
    return {"overall_score": total, "dimensions": averages, "verdict": rubric.overall_verdict(total)}


def _phase_label(phase: Phase | None) -> str:
    if phase is None:
        return "未开始"
    return {
        Phase.IDLE: "待录入",
        Phase.PARSE_RESUME: "解析简历",
        Phase.ANALYZE_JD: "分析岗位",
        Phase.PLAN: "生成计划",
        Phase.INTERVIEW: "面试进行中",
        Phase.CROSS_EXAM: "交叉拷问",
        Phase.EVALUATE: "评分汇总",
        Phase.REPORT: "已出报告",
        Phase.DONE: "已完成",
    }.get(phase, str(phase.value))


_PHASE_NAMES = {
    "idle": "待录入",
    "parse_resume": "解析简历",
    "analyze_jd": "分析岗位",
    "plan": "生成计划",
    "interview": "面试进行中",
    "cross_exam": "交叉拷问",
    "evaluate": "评分汇总",
    "report": "已出报告",
    "done": "已完成",
}


def _phase_name(value: Any) -> str:
    return _PHASE_NAMES.get(str(value or ""), str(value or "—"))


def _short_time(value: Any) -> str:
    if not value:
        return "—"
    return str(value).replace("T", " ").replace("+00:00", "").replace("Z", "")


def _level(score: float) -> str:
    if score >= 4:
        return "优秀"
    if score >= 3:
        return "达标"
    if score >= 2:
        return "偏弱"
    return "不足"

