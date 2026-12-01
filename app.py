"""面面俱到 · 模拟面试多智能体 —— Streamlit 入口。

三个视图：前台应用（录入 → 面试 → 复盘）、后台管理、交互与规则说明。
导航用 `st.navigation(position="hidden")`，顶栏由 `ui.shell` 渲染，
因此部署时只需要 `streamlit run app.py` 一个进程，不需要 FastAPI / Node。
"""

from __future__ import annotations

import streamlit as st

from ui import shell, theme

st.set_page_config(page_title="面面俱到 · 模拟面试", page_icon="🎤", layout="wide")

theme.inject()

st.navigation(list(shell.build_pages().values()), position="hidden").run()
shell.footer()
