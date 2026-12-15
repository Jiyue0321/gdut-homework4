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

import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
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


def launch(application):
    """在后台线程启动 uvicorn，返回地址与停止函数。"""
    uvicorn = pytest.importorskip("uvicorn")

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    server = uvicorn.Server(
        uvicorn.Config(application, host="127.0.0.1", port=port, log_level="warning")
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

    def stop():
        server.should_exit = True
        thread.join(timeout=10)

    return f"http://127.0.0.1:{port}", stop


@pytest.fixture
def app_server_factory(monkeypatch, fake_llm, request):
    """按需启动 uvicorn；测试可以替换存储实现后启动多个实例。"""
    import interview_api
    from agent.config import LLMConfig, VoiceConfig

    config = LLMConfig("https://api.deepseek.test/v1", "fixture-api-key", "fixture-model", use_mcp=False)
    monkeypatch.setattr(interview_api, "load_config", lambda: config)
    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig())
    monkeypatch.setattr(interview_api, "LLMClient", lambda _config: fake_llm)
    monkeypatch.setattr(fake_llm, "close", lambda: None, raising=False)

    def start(*, store=None, dist=None):
        if dist is not None:
            monkeypatch.setattr(interview_api, "DIST", dist)
        elif not (interview_api.DIST / "index.html").is_file():
            pytest.skip("frontend/dist 不存在。" + SETUP_HINT)
        application = interview_api.create_app(store=store) if store is not None else interview_api.create_app()
        url, stop = launch(application)
        request.addfinalizer(stop)
        return url

    return start


@pytest.fixture
def app_server(app_server_factory):
    return app_server_factory()


@pytest.fixture(scope="module")
def gated_build(tmp_path_factory):
    """用构建期口令把前端构建到临时目录，避免改动 frontend/dist。"""
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm or not (frontend / "node_modules").is_dir():
        pytest.skip("缺少 npm 或 frontend/node_modules。" + SETUP_HINT)
    output = tmp_path_factory.mktemp("gated-dist") / "dist"
    try:
        result = subprocess.run(
            [npm, "run", "build", "--", "--outDir", str(output), "--emptyOutDir"],
            cwd=frontend,
            env={**os.environ, "VITE_SITE_GATE": "<REDACTED:credential>"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        pytest.skip(f"构建带口令的前端失败：{exc}。" + SETUP_HINT)
    if result.returncode != 0 or not (output / "index.html").is_file():
        pytest.skip(f"构建带口令的前端失败：{result.stderr[-500:]}。" + SETUP_HINT)
    return output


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


@pytest.mark.slow
def test_history_stats_and_industry_filter(app_server, chromium, local_store):
    from datetime import datetime, timedelta, timezone

    from playwright.sync_api import expect

    from agent.store import InterviewRecord
    from mcp_server.question_bank import industries_in_bank

    today = datetime.now(timezone.utc)
    yesterday = (today - timedelta(days=1)).isoformat(timespec="seconds")
    industry_a, industry_b = industries_in_bank()[1:3]
    records = [
        InterviewRecord(id=str(uuid4()), role="后端A", industry=industry_a, phase="done",
                        overall_score=4.0, created_at=today.isoformat(timespec="seconds")),
        InterviewRecord(id=str(uuid4()), role="前端B", industry=industry_a, phase="interview",
                        created_at=today.isoformat(timespec="seconds")),
        InterviewRecord(id=str(uuid4()), role="数据C", industry=industry_b, phase="done",
                        overall_score=3.0, created_at=yesterday),
        InterviewRecord(id=str(uuid4()), role="测试D", industry=industry_b, phase="interview",
                        created_at=today.isoformat(timespec="seconds")),
    ]
    for record in records:
        local_store.save_interview(record)

    page = chromium.new_page()
    page.goto(f"{app_server}/?view=admin")

    # 统计卡：总量 / 完成数 / 完成率 / 平均分（只有两场带分数）。
    stats = page.locator(".stat")
    expect(stats.filter(has_text="累计面试")).to_contain_text("4")
    expect(stats.filter(has_text="已完成")).to_contain_text("2")
    expect(stats.filter(has_text="完成率")).to_contain_text("50.0%")
    expect(stats.filter(has_text="平均总分")).to_contain_text("3.5 / 5")

    # 近 7 天趋势：今天 3 场、昨天 1 场，峰值柱高 45px。
    trend = page.locator(".trend li")
    expect(trend.last.locator("time")).to_have_attribute("datetime", today.date().isoformat())
    expect(trend.last.locator("b")).to_have_text("3")
    expect(trend.nth(-2).locator("b")).to_have_text("1")
    assert trend.last.locator("span").evaluate("el => el.style.height") == "45px"

    # 行业筛选：两个行业各 2 场；叠加阶段后各剩 1 场；无匹配时显示空态。
    page.get_by_label("历史行业").select_option(industry_a)
    expect(page.get_by_text("共 2 场 · 第 1 / 1 页")).to_be_visible()
    expect(page.get_by_text("后端A", exact=True)).to_be_visible()
    expect(page.get_by_text("数据C", exact=True)).to_have_count(0)

    page.get_by_label("历史阶段").select_option("done")
    expect(page.get_by_text("共 1 场 · 第 1 / 1 页")).to_be_visible()
    expect(page.get_by_text("后端A", exact=True)).to_be_visible()
    expect(page.get_by_text("前端B", exact=True)).to_have_count(0)

    page.get_by_label("历史行业").select_option(industry_b)
    expect(page.get_by_text("共 1 场 · 第 1 / 1 页")).to_be_visible()
    expect(page.get_by_text("数据C", exact=True)).to_be_visible()

    page.get_by_label("历史阶段").select_option("report")
    expect(page.get_by_text("暂无符合条件的面试记录。")).to_be_visible()
    page.close()


@pytest.mark.slow
def test_history_pagination_clamps_after_delete(app_server, chromium, local_store):
    from datetime import datetime, timedelta, timezone

    from playwright.sync_api import expect

    from agent.store import InterviewRecord

    base = datetime.now(timezone.utc) - timedelta(minutes=9)
    records = [
        InterviewRecord(
            id=str(uuid4()), role=f"岗位{i}", phase="interview",
            created_at=(base + timedelta(minutes=i)).isoformat(timespec="seconds"),
        )
        for i in range(9)
    ]
    for record in records:
        local_store.save_interview(record)

    # 本标签页标记为已结束，公开模式下才会出现详情与删除入口。
    page = chromium.new_page()
    page.add_init_script(";".join(
        f"sessionStorage.setItem('mockstar.ended.{record.id}', '1')" for record in records
    ))
    page.goto(f"{app_server}/?view=admin")
    expect(page.get_by_text("共 9 场 · 第 1 / 2 页")).to_be_visible()

    page.get_by_role("button", name="下一页").click()
    expect(page.get_by_text("共 9 场 · 第 2 / 2 页")).to_be_visible()
    expect(page.locator("tbody")).to_contain_text("岗位0")
    page.get_by_role("button", name="详情", exact=True).click()

    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    page.once("dialog", lambda prompt: prompt.accept())
    dialog.get_by_role("button", name="删除记录").click()

    # 末页唯一一条被删除后，应自动回退到最后一页并刷新统计。
    expect(page.get_by_text("共 8 场 · 第 1 / 1 页")).to_be_visible()
    expect(page.locator("tbody")).not_to_contain_text("岗位0")
    expect(page.locator(".stat").filter(has_text="累计面试")).to_contain_text("8")
    page.close()


@pytest.mark.slow
def test_storage_none_hides_history_panel(app_server_factory, chromium):
    from playwright.sync_api import expect

    from agent.store import NullStore

    url = app_server_factory(store=NullStore())
    page = chromium.new_page()
    page.goto(f"{url}/?view=admin")

    expect(page.get_by_role("heading", name="后台管理", level=1)).to_be_visible()
    expect(page.get_by_text("当前未配置持久化存储，历史记录不会保存。")).to_be_visible()
    expect(page.get_by_role("button", name="刷新历史")).to_have_count(0)
    expect(page.get_by_text("累计面试", exact=True)).to_have_count(0)
    expect(page.get_by_label("历史行业")).to_have_count(0)
    expect(page.get_by_text("暂无符合条件的面试记录。")).to_have_count(0)
    page.close()


@pytest.mark.slow
def test_storage_warning_banner(app_server_factory, chromium, local_store, monkeypatch):
    from playwright.sync_api import expect

    from agent.store import StoreError

    def broken(*_args, **_kwargs):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "save_bundle", broken)
    url = app_server_factory(store=local_store)
    page = chromium.new_page()
    page.goto(url)
    page.get_by_role("button", name="填入示例简历").click()
    page.get_by_role("button", name="填入示例 JD").click()
    with page.expect_response(
        lambda response: response.request.method == "PUT" and "/api/interviews/" in response.url,
        timeout=30_000,
    ) as started:
        page.get_by_role("button", name="开始面试").click()
    assert started.value.ok, started.value.text()

    expect(page.get_by_text("面试记录暂时无法保存，请稍后重试。")).to_be_visible()
    expect(page.locator(".qcard .question")).to_be_visible(timeout=30_000)
    page.close()


@pytest.mark.slow
def test_document_import_for_resume_and_jd(app_server, chromium):
    from playwright.sync_api import expect

    page = chromium.new_page()
    page.goto(app_server)
    file_inputs = page.locator('input[type="file"]')
    expect(file_inputs).to_have_count(2)

    # 1. TXT 简历导入成功：回填正文并显示文件名。
    file_inputs.first.set_input_files({
        "name": "resume.txt",
        "mimeType": "text/plain",
        "buffer": "张三，后端开发，三年订单系统经验。".encode("utf-8"),
    })
    expect(page.locator("#resume")).to_have_value("张三，后端开发，三年订单系统经验。")
    expect(page.get_by_text("已导入 resume.txt")).to_be_visible()

    # 2. 不支持的扩展名：后端 422，前端就地提示且不清空已填内容。
    file_inputs.nth(1).set_input_files({
        "name": "jd.docx",
        "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "buffer": b"not-a-real-docx",
    })
    expect(page.get_by_role("alert")).to_have_text("仅支持 PDF、TXT 和 Markdown 文件")
    expect(page.locator("#jd")).to_have_value("")

    # 3. Markdown JD 导入成功后，开始面试按钮可点击。
    file_inputs.nth(1).set_input_files({
        "name": "jd.md",
        "mimeType": "text/markdown",
        "buffer": "# 岗位\n负责订单服务开发。".encode("utf-8"),
    })
    expect(page.locator("#jd")).to_have_value("# 岗位\n负责订单服务开发。")
    expect(page.get_by_text("已导入 jd.md")).to_be_visible()
    expect(page.get_by_role("alert")).to_have_count(0)
    expect(page.get_by_role("button", name="开始面试")).to_be_enabled()
    page.close()


@pytest.mark.slow
def test_admin_tabs_filters_and_deep_link(app_server, chromium):
    from playwright.sync_api import expect

    # 1. 深链直接打开运行日志标签。
    page = chromium.new_page()
    page.goto(f"{app_server}/?view=admin&tab=a4")
    expect(page.get_by_role("heading", name="运行日志")).to_be_visible()
    expect(page.get_by_text("暂无符合条件的日志。")).to_be_visible()

    # 2. 题库筛选、分页与导出。
    page.get_by_role("button", name="题库管理").click()
    expect(page.get_by_role("heading", name="题库管理")).to_be_visible()
    expect(page.get_by_text("匹配 98 / 98 题 · 1 / 10 页")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(10)

    page.get_by_label("搜索题目关键词").fill("没有这种题目的关键词")
    expect(page.get_by_text("匹配 0 / 98 题 · 1 / 1 页")).to_be_visible()
    expect(page.get_by_text("没有匹配的题目。")).to_be_visible()
    expect(page.get_by_role("button", name="导出筛选结果")).to_be_disabled()

    page.get_by_label("搜索题目关键词").fill("")
    expect(page.get_by_text("匹配 98 / 98 题 · 1 / 10 页")).to_be_visible()
    page.get_by_role("button", name="下一页").click()
    expect(page.get_by_text("匹配 98 / 98 题 · 2 / 10 页")).to_be_visible()

    with page.expect_download() as out:
        page.get_by_role("button", name="导出筛选结果").click()
    assert out.value.suggested_filename.endswith(".json")
    assert out.value.path().stat().st_size > 0

    # 3. 系统配置读取 Prompt 模板。
    page.get_by_role("button", name="系统配置").click()
    expect(page.get_by_role("heading", name="系统配置")).to_be_visible()
    expect(page.get_by_text("查看 Prompt 模板")).to_be_visible()
    expect(page.get_by_text("查看行业自动识别关键词")).to_be_visible()

    # 4. 前后台切换后按浏览器后退键，视图与深链标签页一起恢复；前进回到前台。
    nav = page.get_by_role("navigation", name="主导航")
    nav.get_by_role("link", name="前台应用").click()
    expect(page.get_by_role("heading", name="模拟面试", level=1)).to_be_visible()
    page.go_back()
    expect(page.get_by_role("heading", name="运行日志")).to_be_visible()
    page.go_forward()
    expect(page.get_by_role("heading", name="模拟面试", level=1)).to_be_visible()
    page.close()


@pytest.mark.slow
def test_build_gate_unlocks_history_details(
    gated_build, app_server_factory, chromium, local_store, monkeypatch,
):
    from playwright.sync_api import expect

    from agent.store import InterviewRecord

    for role in ("闸门A", "闸门B"):
        local_store.save_interview(InterviewRecord(id=str(uuid4()), role=role, phase="done"))

    # 后端校验同一个口令，前端构建时已注入口令，首请求即成功。
    monkeypatch.setenv("API_ACCESS_TOKEN", "<REDACTED:credential>")
    url = app_server_factory(store=local_store, dist=gated_build)

    page = chromium.new_page()
    page.goto(f"{url}/?view=admin")

    # 不再需要手动输入口令，也不会退回公开模式。
    expect(page.locator("#passcode")).to_have_count(0)
    expect(page.get_by_text("公开模式下，仅显示本标签页发起的面试详情。")).to_have_count(0)
    expect(page.get_by_role("button", name="详情", exact=True)).to_have_count(2)

    # 详情接口确实带上了构建期口令，能打开别人的记录。
    page.get_by_role("button", name="详情", exact=True).first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("heading")).to_contain_text("闸门")
    page.close()
