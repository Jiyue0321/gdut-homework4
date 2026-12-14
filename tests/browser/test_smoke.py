"""浏览器级冒烟测试（B8）：真实 Vue 构建 + 真实 HTTP API。

默认不参与 CI：本模块的用例标记为 ``slow``，``pytest.ini`` 的
``addopts = -m "not slow"`` 会自动跳过。本地运行前先准备环境：

    cd frontend && npm install && npm run build && cd ..
    pip install -r requirements-browser.txt
    playwright install chromium
    pytest tests/browser -m slow

用例使用内存存储与脚本化假模型，全程不访问 Turso、讯飞或真实大模型。
"""

from __future__ import annotations

import socket
import threading
import time
from uuid import uuid4

import pytest

SETUP_HINT = (
    "浏览器冒烟测试需要：1) 在 frontend 目录执行 npm install && npm run build；"
    "2) pip install -r requirements-browser.txt；3) playwright install chromium。"
)
ANSWER = "我负责订单模块的缓存优化，压测后接口耗时从 800ms 降到 120ms。"


@pytest.fixture(scope="module")
def chromium():
    pytest.importorskip("playwright.sync_api", reason="未安装 playwright。" + SETUP_HINT)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - 浏览器缺失属于环境问题，跳过并提示安装步骤
            pytest.skip(f"无法启动 Chromium：{exc}。" + SETUP_HINT)
        yield browser
        browser.close()


@pytest.fixture
def app_server(monkeypatch, fake_llm):
    """在后台线程启动 uvicorn，挂载真实的 frontend/dist 与内存版 API。"""
    uvicorn = pytest.importorskip("uvicorn")
    import interview_api
    from agent.config import LLMConfig, VoiceConfig

    if not (interview_api.DIST / "index.html").is_file():
        pytest.skip("frontend/dist 不存在。" + SETUP_HINT)

    config = LLMConfig("https://api.deepseek.test/v1", "fixture-api-key", "fixture-model", use_mcp=False)
    monkeypatch.setattr(interview_api, "load_config", lambda: config)
    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig())
    monkeypatch.setattr(interview_api, "LLMClient", lambda _config: fake_llm)
    monkeypatch.setattr(fake_llm, "close", lambda: None, raising=False)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    server = uvicorn.Server(
        uvicorn.Config(
            interview_api.create_app(),
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, name="uvicorn-smoke", daemon=True)
    thread.start()

    deadline = time.monotonic() + 20
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError("uvicorn 启动线程已退出，请检查端口是否被占用。")
        if time.monotonic() > deadline:
            raise RuntimeError("uvicorn 启动超时。")
        time.sleep(0.05)

    yield f"http://127.0.0.1:{port}"

    server.should_exit = True
    thread.join(timeout=10)


@pytest.mark.slow
def test_three_views_and_full_interview(app_server, chromium):
    from playwright.sync_api import expect

    page = chromium.new_page()
    page.goto(app_server, wait_until="networkidle")
    expect(page).to_have_title("面面俱到 · 模拟面试")
    nav = page.get_by_role("navigation", name="主导航")

    # 1. 三视图切换：前台 -> 后台 -> 规则 -> 前台。
    expect(page.get_by_role("heading", name="模拟面试", level=1)).to_be_visible()

    nav.get_by_role("link", name="后台管理").click()
    expect(page.get_by_role("heading", name="后台管理", level=1)).to_be_visible()
    expect(page.get_by_role("button", name="题库管理")).to_be_visible()

    nav.get_by_role("link", name="交互与规则说明").click()
    expect(page.get_by_role("heading", name="交互与规则说明", level=1)).to_be_visible()
    expect(page.get_by_text("至少 8 个字")).to_be_visible()

    nav.get_by_role("link", name="前台应用").click()
    expect(page.get_by_role("heading", name="模拟面试", level=1)).to_be_visible()

    # 2. 用示例简历与 JD 启动一场面试。
    page.get_by_role("button", name="填入示例简历").click()
    page.get_by_role("button", name="填入示例 JD").click()
    expect(page.locator("#resume")).not_to_have_value("")
    expect(page.locator("#jd")).not_to_have_value("")

    with page.expect_response(
        lambda response: response.request.method == "PUT"
        and "/api/interviews/" in response.url,
        timeout=30_000,
    ) as started:
        page.get_by_role("button", name="开始面试").click()
    assert started.value.ok, started.value.text()
    expect(page.locator(".qcard .question")).to_be_visible(timeout=30_000)

    # 2.1 后台的“最近面试记录”应立即出现这场面试（内存存储）。
    nav.get_by_role("link", name="后台管理").click()
    expect(page.get_by_role("heading", name="最近面试记录")).to_be_visible()
    expect(page.get_by_text("0 / 6")).to_be_visible()
    nav.get_by_role("link", name="前台应用").click()
    expect(page.locator(".qcard .question")).to_be_visible(timeout=30_000)

    # 3. 逐题作答，直到复盘报告出现（默认 6 道主问题）。
    for _ in range(12):
        if page.get_by_text("加权总分 / 5").is_visible():
            break
        expect(page.locator("#answer")).to_be_visible(timeout=30_000)
        page.locator("#answer").fill(ANSWER)
        with page.expect_response(
            lambda response: response.url.endswith("/answers"), timeout=30_000
        ) as answered:
            page.get_by_role("button", name="提交回答").click()
        assert answered.value.ok, answered.value.text()
        # 等 Vue 把响应渲染成下一题或复盘报告，避免下一轮读到旧 DOM。
        page.wait_for_selector("#answer, [aria-label='面试复盘报告']", state="visible")
    else:
        pytest.fail("连续作答后仍未进入复盘报告。")

    expect(page.locator('[aria-label="面试复盘报告"]')).to_be_visible()
    expect(page.get_by_text("逐题复盘")).to_be_visible()

    # 3.1 用持久化接口读取本场详情，当前面试不得从后台直接删除。
    nav.get_by_role("link", name="后台管理").click()
    expect(page.get_by_text("100.0%", exact=True)).to_be_visible()
    page.get_by_role("button", name="详情", exact=True).click()
    detail = page.get_by_role("dialog")
    expect(detail.get_by_text(ANSWER, exact=True).first).to_be_visible()
    expect(detail.get_by_role("button", name="删除记录")).to_have_count(0)
    for label, suffix in (("下载 Markdown", ".md"), ("下载 PDF", ".pdf")):
        with page.expect_download() as out:
            detail.get_by_role("button", name=label).click()
        assert out.value.suggested_filename.endswith(suffix)
        assert out.value.path().stat().st_size > 0
    detail.get_by_role("button", name="关闭").click()
    nav.get_by_role("link", name="前台应用").click()

    # 4. 「再面一次」回到录入页，验证会话清理与表单复位。
    with page.expect_response(
        lambda response: response.request.method == "DELETE"
        and "/api/interviews/" in response.url,
        timeout=30_000,
    ) as ended:
        page.get_by_role("button", name="再面一次").click()
    assert ended.value.status == 204
    expect(page.get_by_role("button", name="开始面试")).to_be_visible()
    expect(page.locator("#resume")).to_have_value("")

    nav.get_by_role("link", name="后台管理").click()
    page.get_by_role("button", name="详情", exact=True).click()
    expect(detail.get_by_role("button", name="下载 PDF")).to_have_count(0)
    page.once("dialog", lambda dialog: dialog.dismiss())
    detail.get_by_role("button", name="删除记录").click()
    expect(detail).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    detail.get_by_role("button", name="删除记录").click()
    expect(page.get_by_text("暂无符合条件的面试记录。")).to_be_visible()
    page.close()


@pytest.mark.slow
def test_history_filters_and_gate(app_server, chromium, local_store, monkeypatch):
    from playwright.sync_api import expect
    from agent.store import InterviewRecord

    for i in range(9):
        local_store.save_interview(InterviewRecord(
            id=str(uuid4()), role=f"岗位{i}", phase="done" if i == 0 else "interview",
        ))
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{app_server}/?view=admin")
    expect(page.get_by_text("共 9 场 · 第 1 / 2 页")).to_be_visible()
    expect(page.get_by_role("button", name="详情", exact=True)).to_have_count(0)
    page.get_by_role("button", name="下一页").click()
    expect(page.get_by_text("共 9 场 · 第 2 / 2 页")).to_be_visible()
    page.get_by_label("历史阶段").select_option("done")
    expect(page.get_by_text("共 1 场 · 第 1 / 1 页")).to_be_visible()
    expect(page.get_by_text("岗位0", exact=True)).to_be_visible()

    monkeypatch.setenv("API_ACCESS_TOKEN", "test-access")
    page.reload()
    page.get_by_label("请输入有效的服务访问口令。").fill("test-access")
    page.get_by_role("button", name="重新连接").click()
    expect(page.get_by_role("button", name="详情", exact=True)).to_have_count(8)
    page.get_by_role("button", name="系统配置").click()
    page.get_by_text("查看 Prompt 模板").click()
    expect(page.locator("#prompt-template option").first).to_be_attached()
    page.close()


@pytest.mark.slow
def test_reconnect_from_sleep_and_throttling(app_server, chromium):
    from playwright.sync_api import expect

    page = chromium.new_page()
    background_requests = []
    page.on("request", lambda req: background_requests.append(req.url))
    page.route("**/api/config", lambda route: route.fulfill(status=400, body=""), times=1)
    page.goto(app_server)
    expect(page.get_by_role("link", name="打开后端页面")).to_be_visible()
    page.route("**/api/config", lambda route: route.fulfill(
        status=429, headers={"Retry-After": "15"}, body="",
    ), times=1)
    page.get_by_role("button", name="重新连接").click()
    expect(page.get_by_text("请求过于频繁，请在 15 秒后重试。")).to_be_visible()
    page.get_by_role("button", name="重新连接").click()
    page.get_by_role("button", name="填入示例简历").click()
    page.get_by_role("button", name="填入示例 JD").click()
    expect(page.get_by_role("button", name="开始面试")).to_be_enabled()
    for path in ("/api/history", "/api/stats", "/api/admin/config"):
        assert not any(path in url for url in background_requests)
    page.close()
