"""页面外壳：路由表、顶部导航条与页脚。

导航用 `st.page_link` 渲染真实链接，配合 `st.navigation(position="hidden")`
得到「无侧边栏 + 顶部切换」的效果，与原型一致。

本模块是**唯一**的路由表：`app.py` 与各页面都从这里取 `st.Page`，
避免出现「入口定义了页面、页面又反过来依赖入口」的循环。
"""

from __future__ import annotations

import streamlit as st

# (页面 id, 标题, url_path, 是否默认页)
PAGE_SPECS: tuple[tuple[str, str, str, bool], ...] = (
    ("front", "前台应用", "", True),
    ("admin", "后台管理", "admin", False),
    ("rules", "交互与规则说明", "rules", False),
)

BRAND = (
    '<div class="ms-brand"><span class="mark">面</span>'
    "<span><span class=\"t\">面面俱到</span>"
    '<span class="s">MOCKSTAR · 模拟面试多智能体</span></span></div>'
)

TEAM_TAG = '<span class="ms-teamtag">有备而来队</span>'

_pages: dict[str, st.Page] | None = None


def build_pages() -> dict[str, st.Page]:
    """构造三个页面的 `st.Page`；首次调用时延迟导入页面模块以避开循环依赖。"""
    global _pages
    if _pages is not None:
        return _pages
    from ui import admin, front, rules

    renderers = {"front": front.render, "admin": admin.render, "rules": rules.render}
    _pages = {
        key: st.Page(renderers[key], title=title, url_path=path or None, default=default)
        for key, title, path, default in PAGE_SPECS
    }
    return _pages


def topbar(active: str) -> None:
    """顶部导航：左侧品牌，右侧三个胶囊链接（当前页白底蓝字），末尾团队标签。"""
    pages = build_pages()
    with st.container(key="topbar"):
        brand, nav = st.columns([1, 1.35], vertical_alignment="center")
        brand.markdown(BRAND, unsafe_allow_html=True)
        with nav, st.container(key="topnav"):
            columns = st.columns([1, 1, 1, 0.62], vertical_alignment="center")
            for column, (key, title, *_rest) in zip(columns[:3], PAGE_SPECS):
                with column:
                    nav_key = "navlink_current" if key == active else f"navlink_{key}"
                    with st.container(key=nav_key):
                        st.page_link(pages[key], label=title)
            columns[3].markdown(TEAM_TAG, unsafe_allow_html=True)


def footer() -> None:
    st.markdown('<div class="ms-foot">有备而来队 · 面面俱到</div>', unsafe_allow_html=True)
