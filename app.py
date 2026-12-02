"""面面俱到 · 模拟面试多智能体 —— Streamlit 入口。

三个视图：前台应用（录入 → 面试 → 复盘）、后台管理、交互与规则说明。
导航用 `st.navigation(position="hidden")`，顶栏由 `ui.shell` 渲染。
Streamlit 页面和面试 API 由同一个 Python 进程提供。
"""

from __future__ import annotations

import streamlit as st

from ui import shell, theme


def main() -> None:
    st.set_page_config(page_title="面面俱到 · 模拟面试", page_icon="🎤", layout="wide")

    theme.inject()

    st.navigation(list(shell.build_pages().values()), position="hidden").run()
    shell.footer()


if __name__ == "__main__":
    main()
else:
    from contextlib import asynccontextmanager

    from starlette.routing import Mount

    from interview_api import create_app

    interview_api = create_app(serve_frontend=False, streamlit_cloud=True)

    @asynccontextmanager
    async def api_lifespan(_app: st.App):
        async with interview_api.router.lifespan_context(interview_api):
            yield

    base_path = st.get_option("server.baseUrlPath").strip("/")
    api_mount = f"/{base_path}/mockstar" if base_path else "/mockstar"
    app = st.App(__file__, routes=[Mount(api_mount, app=interview_api)], lifespan=api_lifespan)
