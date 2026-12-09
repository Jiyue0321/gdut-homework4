"""MCP 工具服务的包装层测试：直接调用注册函数，不启动 stdio 子进程。"""

from __future__ import annotations

import base64
import json

from mcp_server import interview_server as server
from mcp_server import toolkit


def test_loads_handles_json_strings_and_fallbacks():
    assert server._loads('{"a": 1}', {}) == {"a": 1}
    assert server._loads("不是 JSON", []) == []
    assert server._loads(None, {"default": True}) == {"default": True}
    assert server._loads([1, 2], []) == [1, 2]


def test_resume_and_competency_wrappers_return_json():
    resume = json.loads(server.check_resume_quality("教育：本科\n项目：做了网站\n技能：Python"))
    assert resume["length"] > 0
    matched = json.loads(
        server.match_competencies(
            '[{"name":"系统设计","required_level":4,"resume_level":2}]'
        )
    )
    assert matched["gaps"][0]["competency"] == "系统设计"
    # 非法 JSON 不能抛异常，按空列表处理。
    assert json.loads(server.match_competencies("坏数据"))["radar"] == []


def test_question_and_industry_wrappers():
    questions = json.loads(server.pick_questions('["系统设计"]', "tech", 2))
    assert len(questions) == 2
    assert isinstance(json.loads(server.list_competencies()), list)
    assert "互联网后端" in json.loads(server.list_industries())
    assert isinstance(server.detect_industry("后端开发实习生，熟悉 Python"), str)


def test_extract_document_wrapper_decodes_and_reports_errors():
    data = base64.b64encode("岗位要求：熟悉 Python".encode("utf-8")).decode("ascii")
    assert json.loads(server.extract_document("jd.txt", data))["text"] == "岗位要求：熟悉 Python"
    assert server.extract_document("jd.txt", "不是 base64").startswith("错误")
    bad = base64.b64encode(b"MZ").decode("ascii")
    assert server.extract_document("resume.exe", bad).startswith("错误")


def test_score_wrappers():
    aggregate = json.loads(
        server.aggregate_scores(
            '[{"competency":"系统设计","score":4}]', '{"系统设计":1.0}'
        )
    )
    assert aggregate["overall_score"] == 4.0
    assert json.loads(server.merge_cross_exam("[2, 4, 3]"))["merged"] == 3


def test_report_wrappers_serialize_markdown_and_pdf():
    report = json.dumps({"role_title": "后端开发实习生", "overall_score": 3.2}, ensure_ascii=False)
    assert server.render_report_md(report).startswith("# ")
    pdf = json.loads(server.render_report_pdf(report))
    assert base64.b64decode(pdf["pdf_base64"]).startswith(b"%PDF-")
    assert pdf["bytes"] > 0


def test_export_wrappers_write_into_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(toolkit, "resolve_safe", lambda name: tmp_path / name)
    monkeypatch.setattr(toolkit, "display_path", lambda path: path.name)

    assert json.loads(server.export_report("report.md", "# 报告"))["path"] == "report.md"
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == "# 报告"

    report = json.dumps({"role_title": "岗位", "overall_score": 3.0}, ensure_ascii=False)
    assert json.loads(server.export_report_pdf("report.pdf", report))["path"] == "report.pdf"
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF-")

    assert server.export_report("report.exe", "x").startswith("错误")
    assert server.export_report_pdf("report.md", report).startswith("错误")


def test_get_current_time_returns_text():
    assert server.get_current_time()
