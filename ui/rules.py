"""交互与规则说明：页面流转、提交规则与数据范围。

内容来自设计原型的「交互与规则说明」视图，纯静态，不读任何会话状态。
"""

from __future__ import annotations

import streamlit as st

from ui import components, shell

STAGES = (
    ("录入简历与 JD", "粘贴文字或导入文件"),
    ("模拟面试", "逐题作答、追问与评分"),
    ("复盘报告", "能力得分、改进建议与导出"),
    ("再面一次", "结束会话并回到录入页"),
)

RULES = (
    ("开始面试", "填写有效的简历与岗位 JD 后，可以开始面试。"),
    ("示例填充", "可一键填入示例简历或岗位 JD。"),
    ("文件导入", "PDF、TXT、Markdown 文件不超过 10 MB。导入的文字可以编辑。"),
    ("提交回答", "回答至少 8 个字。服务端会过滤典型的系统反馈。"),
    ("自适应追问", "AI 面试官根据回答决定是否追问，每道主问题最多追问一次。"),
    ("面试进度", "显示当前主问题和总题数，默认 6 题。"),
    ("展开详情", "当前题可展开考察要点，已答题可展开评分依据。"),
    ("报告下载", "Markdown 和 PDF 共用页面报告中的评分与建议。"),
    ("失败重试", "出题或生成复盘失败时，可以从当前阶段重试。"),
    ("再面一次", "复盘后可以清空本场面试并重新录入。"),
)

DATA_NOTES = (
    "Python 面试引擎分析简历与 JD，结合题库让三位 AI 面试官出题、追问并评分。",
    "复盘雷达图展示岗位要求、简历评估和面试实测得分。",
    "后台题库可以按行业、面试官角色和关键词筛选，并导出筛选结果。",
    "面试记录与调用日志保存在 Python 进程内，刷新页面后仍可继续。",
    "简历和 JD 由 Python 服务解析，扫描版 PDF 需要先识别文字。",
)


def render() -> None:
    shell.topbar("rules")
    st.markdown(
        components.view_head("交互与规则说明", "查看面试流程、提交规则和后台数据范围。"),
        unsafe_allow_html=True,
    )

    with components.card("flow"):
        st.markdown(components.h2("页面流转"), unsafe_allow_html=True)
        st.markdown(components.flow(STAGES), unsafe_allow_html=True)

    left, right = st.columns(2, gap="medium")
    with left, components.card("rules"):
        st.markdown(components.h2("交互规则"), unsafe_allow_html=True)
        rows = [
            (f'<strong>{label}</strong>', detail) for label, detail in RULES
        ]
        st.markdown(components.table(["交互", "规则与反馈"], rows), unsafe_allow_html=True)
    with right, components.card("data"):
        st.markdown(components.h2("面试数据"), unsafe_allow_html=True)
        for item in DATA_NOTES:
            st.markdown(f"- {item}")
