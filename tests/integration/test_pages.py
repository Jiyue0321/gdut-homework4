"""页面外壳与静态页：确认路由、顶栏与主题真的渲染出来了。

样式本身靠肉眼走查，这里只守住「页面能跑、结构没丢」这条底线。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "app.py"
TIMEOUT = 90

RULES_SCRIPT = "from ui.rules import render\nrender()"


@pytest.fixture
def app() -> AppTest:
    page = AppTest.from_file(str(APP), default_timeout=TIMEOUT)
    page.run()
    return page


def _markdown(page: AppTest) -> str:
    return " ".join(str(item.value) for item in page.markdown)


def test_home_renders_without_exception(app: AppTest):
    assert not app.exception, [error.value for error in app.exception]
    assert "填写简历和 JD" in " ".join(info.value for info in app.info)


def test_theme_and_topbar_are_injected(app: AppTest):
    html = _markdown(app)
    assert "--ms-blue" in html
    assert "ms-brand" in html
    assert "面面俱到" in html


def test_topbar_links_cover_three_views(app: AppTest):
    labels = [link.label for link in app.page_link]
    assert labels[:3] == ["前台应用", "后台管理", "交互与规则说明"]


def test_footer_is_rendered(app: AppTest):
    assert "有备而来队" in _markdown(app)


def test_rules_page_lists_flow_and_rule_table():
    page = AppTest.from_string(RULES_SCRIPT, default_timeout=TIMEOUT)
    page.run()
    assert not page.exception, [error.value for error in page.exception]
    html = _markdown(page)
    assert "页面流转" in html
    assert "交互规则" in html
    assert "至少 8 个字" in html
    assert "ms-flow" in html


def test_rules_page_has_no_session_dependency():
    page = AppTest.from_string(RULES_SCRIPT, default_timeout=TIMEOUT)
    page.run()
    assert "session" not in page.session_state
