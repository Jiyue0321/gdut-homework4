from types import SimpleNamespace
from time import monotonic
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from streamlit.runtime import Runtime

import interview_api
from agent.config import AccessConfig, LLMConfig, RateLimitConfig, VoiceConfig
from agent.state import FinalReport, Phase, TurnDecision
from agent.store import InterviewRecord, StoreError
from agent.tools import LocalTools
from tests.fakes import make_question, make_score

ACCESS = "s3" + "cret"
ANSWER = "我负责订单模块的缓存优化，完成压测后接口耗时从 800ms 降到 120ms。"


def test_streamlit_mount_serves_api_alongside_original_home(monkeypatch):
    from app import app as streamlit_app

    monkeypatch.setattr(Runtime, "_instance", None)
    with TestClient(streamlit_app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "Streamlit" in home.text
        config = client.get("/mockstar/api/config")
        assert config.status_code == 200
        assert config.headers["cache-control"] == "no-store"
        assert "configured" in config.json()
        assert client.get("/mockstar/").status_code == 404
        invalid = client.post(f"/mockstar/api/interviews/{uuid4()}/answers", json={})
        assert invalid.status_code == 400
        assert invalid.json()["detail"] == "请求参数无效，请检查输入内容及长度。"


@pytest.fixture
def api_client(monkeypatch, fake_llm):
    config = LLMConfig("https://api.deepseek.com/v1", "fixture-api-key", "test-model", use_mcp=False)
    monkeypatch.setattr(interview_api, "load_config", lambda: config)
    monkeypatch.setattr(interview_api, "LLMClient", lambda _: fake_llm)
    monkeypatch.setattr(fake_llm, "close", lambda: None, raising=False)
    with TestClient(interview_api.create_app()) as client:
        yield client


@pytest.fixture
def protected_client(api_client, monkeypatch):
    """打开访问口令后的客户端；每个请求都必须带正确的头。"""
    monkeypatch.setattr(
        interview_api, "load_access_config", lambda: AccessConfig(token=ACCESS)
    )
    return api_client


def test_access_token_is_required_for_data_endpoints(protected_client):
    unauthorized = protected_client.get("/api/history")
    assert unauthorized.status_code == 401
    assert unauthorized.headers["www-authenticate"] == "Bearer"
    assert protected_client.get("/api/history", headers={"X-API-Token": "wrong"}).status_code == 401

    assert protected_client.get("/api/history", headers={"X-API-Token": ACCESS}).status_code == 200
    bearer = protected_client.get(
        "/api/history", headers={"Authorization": "Bearer " + ACCESS}
    )
    assert bearer.status_code == 200


def test_access_token_guards_session_and_config_but_not_question_bank(protected_client):
    session_url = f"/api/interviews/{uuid4()}"
    assert protected_client.get(session_url).status_code == 401
    assert protected_client.get("/api/config").status_code == 401
    # 题库是前台渲染选项所需的公开元数据，不应被口令挡住。
    assert protected_client.get("/api/questions").status_code == 200
    # 带对口令后按正常业务返回：没有该会话就是 404。
    assert protected_client.get(
        session_url, headers={"X-API-Token": ACCESS}
    ).status_code == 404


def test_access_disabled_by_default(api_client, monkeypatch):
    monkeypatch.setattr(interview_api, "load_access_config", lambda: AccessConfig())
    assert api_client.get("/api/history").status_code == 200
    assert api_client.get("/api/config").status_code == 200


def test_full_interview_and_session_revision(api_client, fake_llm, resume_text, jd_text):
    start_input = {"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}
    url = f"/api/interviews/{uuid4()}"
    fake_llm.responses[TurnDecision] = [
        TurnDecision(score=make_score(2), question=make_question("请解释指标的采集方式"), is_followup=True),
        fake_llm.responses[TurnDecision],
    ]
    final_report = fake_llm.responses[FinalReport]
    fake_llm.responses[FinalReport] = [RuntimeError("internal fixture failure"), final_report]

    first = api_client.put(url, json=start_input)
    assert first.status_code == 200
    state = first.json()
    assert state["phase"] == "interview"
    assert state["total_questions"] == 6
    assert state["question"]["text"]
    assert api_client.put(url, json=start_input).json()["question"] == state["question"]
    assert api_client.get(f"/api/interviews/{uuid4()}").status_code == 404
    assert api_client.post(f"{url}/answers", json={"revision": 0, "answer": "太短"}).status_code == 422

    answer_body = {"revision": 0, "answer": ANSWER}
    state = api_client.post(f"{url}/answers", json=answer_body).json()
    assert state["is_followup"]
    assert state["question_index"] == 0
    assert len(state["turns"]) == 1
    assert api_client.post(f"{url}/answers", json=answer_body).status_code == 409
    assert api_client.get(url).json()["revision"] == 1
    assert api_client.get(f"{url}/report/md").status_code == 409

    for _ in range(6):
        response = api_client.post(f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER})
        assert response.status_code == 200, response.text
        state = response.json()
    assert state["phase"] == "report"
    # 阶段已结束，再提交答案应被拒绝，而不是覆盖报告。
    assert api_client.post(
        f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER}
    ).status_code == 409
    assert state["report"]["cross_exam"]["scores"].keys() == {"hr", "tech", "pressure"}
    assert not state["has_narrative"]
    assert "internal fixture failure" not in state["error"]
    assert state["logs"] and state["metrics"]["llm_calls"] > 0

    state = api_client.post(f"{url}/retry", json={"revision": state["revision"]}).json()
    assert state["phase"] == "done"
    assert state["report"]["sample_answer"] == final_report["sample_answer"]
    markdown = api_client.get(f"{url}/report/md")
    pdf = api_client.get(f"{url}/report/pdf")
    assert markdown.status_code == pdf.status_code == 200
    assert final_report["sample_answer"] in markdown.text
    assert pdf.content.startswith(b"%PDF-")
    assert b"/FontFile2" in pdf.content
    assert api_client.delete(url).status_code == 204
    assert api_client.get(url).status_code == 404


def test_catalog_and_document_upload(api_client):
    config = api_client.get("/api/config")
    assert config.json()["configured"]
    assert config.json()["tool_count"] > 0
    assert "fixture-api-key" not in config.text
    assert config.headers["cache-control"] == "no-store"
    bank = api_client.get("/api/questions").json()
    assert len(bank["questions"]) >= 98
    assert "互联网后端" in bank["industries"]
    response = api_client.post(
        "/api/documents/extract",
        params={"filename": "岗位.md"},
        content="岗位要求：熟悉 Python".encode(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200
    assert response.json()["text"] == "岗位要求：熟悉 Python"


def test_start_requires_model_configuration(monkeypatch, resume_text, jd_text):
    config = LLMConfig("https://api.deepseek.com/v1", "", "test-model", use_mcp=False)
    monkeypatch.setattr(interview_api, "load_config", lambda: config)
    with TestClient(interview_api.create_app()) as client:
        assert not client.get("/api/config").json()["configured"]
        response = client.put(f"/api/interviews/{uuid4()}", json={"resume": resume_text, "jd": jd_text})
        assert response.status_code == 503
        assert "OPENAI_API_KEY" in response.json()["detail"]

def test_config_exposes_voice_and_storage(api_client):
    body = api_client.get("/api/config").json()
    assert body["storage"] == "memory"
    assert set(body["voice"]) == {"enabled", "configured", "language"}


def test_config_does_not_expose_prompts_or_keywords(api_client):
    body = api_client.get("/api/config").json()
    assert "prompts" not in body
    assert "industry_keywords" not in body


def test_admin_config_exposes_prompts_and_keywords(api_client):
    body = api_client.get("/api/admin/config").json()
    assert "RESUME_ANALYST" in body["prompts"]
    assert body["industry_keywords"]


def test_admin_config_requires_access_token_when_enabled(protected_client):
    assert protected_client.get("/api/admin/config").status_code == 401
    authorized = protected_client.get("/api/admin/config", headers={"X-API-Token": ACCESS})
    assert authorized.status_code == 200


def test_asr_is_disabled_without_credentials(monkeypatch, api_client):
    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig())
    response = api_client.post(
        "/api/asr", content=b"\x00\x00",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 503


def test_asr_rejects_non_binary_payload(monkeypatch, api_client):
    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig(True, "app", "key", "sec"))
    assert api_client.post("/api/asr", json={}).status_code == 415


def test_asr_returns_transcript(monkeypatch, api_client):
    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig(True, "app", "key", "sec"))

    class Fake:
        def transcribe(self, audio: bytes) -> str:
            assert audio == b"\x00\x00"
            return "我负责订单模块"

    monkeypatch.setattr(interview_api, "build_asr", lambda _config: Fake())
    response = api_client.post(
        "/api/asr", content=b"\x00\x00",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200
    assert response.json() == {"text": "我负责订单模块"}


def test_asr_maps_recognition_failure_to_422(monkeypatch, api_client):
    from agent.asr_xfyun import ASRError

    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig(True, "app", "key", "sec"))

    class Fake:
        def transcribe(self, audio: bytes) -> str:
            raise ASRError("没有识别到有效语音，请靠近麦克风重新作答。")

    monkeypatch.setattr(interview_api, "build_asr", lambda _config: Fake())
    response = api_client.post(
        "/api/asr", content=b"\x00\x00",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 422
    assert "有效语音" in response.json()["detail"]


def test_history_lists_started_interview(api_client, fake_llm, resume_text, jd_text):
    url = f"/api/interviews/{uuid4()}"
    started = api_client.put(url, json={"resume": resume_text, "jd": jd_text, "industry": "互联网后端"})
    assert started.status_code == 200
    body = api_client.get("/api/history?limit=5").json()
    assert body["storage"] == "memory"
    assert body["total"] == 1
    assert body["limit"] == 5
    assert body["offset"] == 0
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["phase"] == "interview"
    assert item["total_questions"] == 6
    assert item["answered"] == 0


def test_history_supports_pagination_and_filters(api_client, local_store):
    for index in range(60):
        local_store.save_interview(InterviewRecord(
            id=f"i{index:02d}",
            industry="互联网后端" if index % 2 else "通用",
            phase="done" if index < 30 else "interview",
            created_at=f"2026-12-09T00:{index:02d}:00+00:00",
        ))

    body = api_client.get("/api/history?limit=10&offset=50").json()
    assert body["total"] == 60
    assert body["limit"] == 10
    assert body["offset"] == 50
    assert [item["id"] for item in body["items"]] == [
        f"i{index:02d}" for index in range(9, -1, -1)
    ]

    filtered = api_client.get(
        "/api/history?industry=互联网后端&phase=done&limit=5"
    ).json()
    assert filtered["total"] == 15
    assert len(filtered["items"]) == 5
    assert all(item["industry"] == "互联网后端" for item in filtered["items"])
    assert all(item["phase"] == "done" for item in filtered["items"])


def test_history_rejects_negative_offset(api_client):
    assert api_client.get("/api/history?offset=-1").status_code == 422


def test_history_detail_returns_summary_and_answers(
    api_client, fake_llm, resume_text, jd_text
):
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    state = api_client.put(
        url, json={"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}
    ).json()
    answered = api_client.post(
        f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER}
    )
    assert answered.status_code == 200

    body = api_client.get(f"/api/history/{interview_id}").json()
    assert body["storage"] == "memory"
    assert body["item"]["id"] == interview_id
    assert body["item"]["industry"] == "互联网后端"
    assert body["item"]["answered"] == 1
    [answer] = body["answers"]
    assert answer["index"] == 0
    assert answer["question"]
    assert answer["answer"] == ANSWER
    assert isinstance(answer["is_followup"], bool)


def test_history_detail_returns_404_for_unknown_id(api_client):
    response = api_client.get(f"/api/history/{uuid4()}")
    assert response.status_code == 404
    assert "未找到" in response.json()["detail"]


def test_history_detail_maps_store_failure_to_503(api_client, local_store, monkeypatch):
    def broken(_interview_id):
        raise interview_api.StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "find", broken)
    response = api_client.get(f"/api/history/{uuid4()}")
    assert response.status_code == 503
    assert "暂时不可用" in response.json()["detail"]


def test_start_rejects_industry_outside_question_bank(api_client, resume_text, jd_text):
    response = api_client.put(
        f"/api/interviews/{uuid4()}",
        json={"resume": resume_text, "jd": jd_text, "industry": "不存在的行业"},
    )
    assert response.status_code == 422
    assert "题库" in response.json()["detail"]


def test_retry_is_rejected_when_phase_has_no_error(api_client, resume_text, jd_text):
    url = f"/api/interviews/{uuid4()}"
    state = api_client.put(url, json={"resume": resume_text, "jd": jd_text}).json()
    response = api_client.post(f"{url}/retry", json={"revision": state["revision"]})
    assert response.status_code == 409
    assert "无需重试" in response.json()["detail"]


def test_start_maps_orchestrator_exception_to_502(monkeypatch, api_client, resume_text, jd_text):
    class FailingOrchestrator:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def start(self, *_args, **_kwargs):
            raise RuntimeError("模型初始化爆炸")

        def close(self) -> None:
            pass

    monkeypatch.setattr(interview_api, "Orchestrator", FailingOrchestrator)
    response = api_client.put(
        f"/api/interviews/{uuid4()}", json={"resume": resume_text, "jd": jd_text}
    )
    assert response.status_code == 502
    assert "无法启动面试" in response.json()["detail"]


def test_start_maps_idle_session_to_public_error(monkeypatch, api_client, resume_text, jd_text):
    class IdleOrchestrator:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def start(self, *_args, **_kwargs):
            return SimpleNamespace(phase=Phase.IDLE, error="面试官没有给出问题，请重试")

        def close(self) -> None:
            pass

    monkeypatch.setattr(interview_api, "Orchestrator", IdleOrchestrator)
    response = api_client.put(
        f"/api/interviews/{uuid4()}", json={"resume": resume_text, "jd": jd_text}
    )
    assert response.status_code == 502
    assert "没有给出下一题" in response.json()["detail"]


def test_persistence_failure_does_not_break_interview(
    api_client, local_store, monkeypatch, resume_text, jd_text
):
    def broken(_interview, _answers, _state):
        raise RuntimeError("数据库挂了")

    monkeypatch.setattr(local_store, "save_bundle", broken)
    started = api_client.put(
        f"/api/interviews/{uuid4()}", json={"resume": resume_text, "jd": jd_text}
    )
    assert started.status_code == 200
    assert started.json()["phase"] == "interview"
    assert api_client.get("/api/history").json()["items"] == []


def test_persist_skips_session_that_never_started(local_store):
    # 直接调用内部函数，确认空会话不会写库、也不会报错。
    interview_api.persist(local_store, uuid4(), interview_api.Entry())
    assert local_store.history() == []


def test_asr_rejects_oversized_audio(monkeypatch, api_client):
    monkeypatch.setattr(interview_api, "load_voice_config", lambda: VoiceConfig(True, "app", "key", "sec"))
    monkeypatch.setattr(interview_api, "ASR_MAX_BYTES", 4)
    response = api_client.post(
        "/api/asr", content=b"12345",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 413
    assert "180 秒" in response.json()["detail"]


def test_document_extract_rejects_wrong_content_type(api_client):
    response = api_client.post("/api/documents/extract", params={"filename": "resume.txt"}, json={})
    assert response.status_code == 415


def test_document_extract_rejects_oversized_file(monkeypatch, api_client):
    monkeypatch.setattr(interview_api, "MAX_BYTES", 4)
    response = api_client.post(
        "/api/documents/extract",
        params={"filename": "resume.txt"},
        content=b"12345",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]


def test_document_extract_maps_unsupported_format_to_422(api_client):
    response = api_client.post(
        "/api/documents/extract",
        params={"filename": "resume.exe"},
        content=b"MZ",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 422
    assert "仅支持" in response.json()["detail"]


def test_interviews_rejects_concurrent_request_on_same_session():
    interviews = interview_api.Interviews()
    key = uuid4()
    with interviews.use(key, create=True):
        with pytest.raises(HTTPException) as error:
            with interviews.use(key):
                pass
    assert error.value.status_code == 409
    interviews.close()


def test_interviews_rejects_when_all_sessions_busy(monkeypatch):
    """容量满且会话都在处理请求时，无法淘汰，只能 503。"""
    monkeypatch.setattr(interview_api, "MAX_SESSIONS", 1)
    interviews = interview_api.Interviews()
    with interviews.use(uuid4(), create=True):
        with pytest.raises(HTTPException) as error:
            with interviews.use(uuid4(), create=True):
                pass
    assert error.value.status_code == 503
    interviews.close()


def test_interviews_closes_restored_session_when_capacity_full(monkeypatch):
    """恢复出会话但容量已满时，不能把多余会话留在内存，应关闭并 503。"""
    monkeypatch.setattr(interview_api, "MAX_SESSIONS", 1)
    interviews = interview_api.Interviews()
    closed = []
    restored = interview_api.Entry(
        orchestrator=SimpleNamespace(close=lambda: closed.append("orchestrator")),
        client=SimpleNamespace(close=lambda: closed.append("client")),
    )
    with interviews.use(uuid4(), create=True):
        with pytest.raises(HTTPException) as error:
            with interviews.use(uuid4(), restore=lambda: restored):
                pass
    assert error.value.status_code == 503
    assert closed == ["orchestrator", "client"]
    interviews.close()


def test_interviews_evicts_least_recently_used_idle_session(monkeypatch):
    """容量满时淘汰最久未用的空闲会话，而不是直接拒绝新会话。"""
    monkeypatch.setattr(interview_api, "MAX_SESSIONS", 2)
    interviews = interview_api.Interviews()
    stale, recent, latest = uuid4(), uuid4(), uuid4()

    with interviews.use(stale, create=True):
        pass
    with interviews.use(recent, create=True):
        pass
    # 直接设定最近使用时间，避免依赖系统时钟精度：stale 更久没被用过。
    interviews.entries[stale].touched = monotonic() - 10
    interviews.entries[recent].touched = monotonic() - 5
    with interviews.use(latest, create=True):
        pass

    assert set(interviews.entries) == {recent, latest}
    assert stale not in interviews.entries
    interviews.close()


def test_interviews_drops_expired_sessions(monkeypatch):
    monkeypatch.setattr(interview_api, "SESSION_TTL", 0)
    interviews = interview_api.Interviews()
    stale = uuid4()
    with interviews.use(stale, create=True):
        pass
    with interviews.use(uuid4(), create=True):
        pass
    assert stale not in interviews.entries
    interviews.close()


def test_current_session_requires_started_interview():
    with pytest.raises(HTTPException) as error:
        interview_api.current_session(interview_api.Entry())
    assert error.value.status_code == 404


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("", ""),
        ("大模型鉴权失败：bad key", "大模型鉴权失败"),
        ("大模型响应超时", "大模型响应超时"),
        ("没有拿到题目", "没有给出下一题"),
        ("面试官没有给出问题，请重试", "没有给出下一题"),
        ("其它内部错误", "面试处理失败"),
    ],
)
def test_public_error_only_exposes_safe_messages(message, expected):
    assert expected in interview_api.public_error(message) or (
        expected == "" and interview_api.public_error(message) == ""
    )


def test_session_recovers_after_process_restart(api_client, resume_text, jd_text):
    """模拟进程重启：新 app 只有持久化层，仍能从同一 ID 续答。"""
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    start_input = {"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}

    with TestClient(interview_api.create_app()) as first:
        state = first.put(url, json=start_input).json()
        state = first.post(
            f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER}
        ).json()
        assert state["revision"] == 1
        expected_question = state["question"]["text"]

    with TestClient(interview_api.create_app()) as second:
        restored = second.get(url)
        assert restored.status_code == 200
        body = restored.json()
        assert body["revision"] == 1
        assert body["question"]["text"] == expected_question
        assert len(body["turns"]) == 1

        advanced = second.post(
            f"{url}/answers", json={"revision": 1, "answer": ANSWER}
        )
        assert advanced.status_code == 200
        assert advanced.json()["revision"] == 2


def test_call_logs_survive_restart(api_client, resume_text, jd_text):
    """模拟进程重启：历史详情仍能读到模型/工具调用统计，而不是空记录。"""
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    start_input = {"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}

    with TestClient(interview_api.create_app()) as first:
        state = first.put(url, json=start_input).json()
        state = first.post(
            f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER}
        ).json()
        assert state["metrics"]["llm_calls"] > 0

    with TestClient(interview_api.create_app()) as second:
        body = second.get(f"/api/history/{interview_id}").json()
        assert body["metrics"]["llm_calls"] > 0
        assert body["metrics"]["tool_calls"] >= 1
        assert "llm_errors" in body["metrics"]
        assert body["logs"]


def test_finished_session_exports_report_after_restart(api_client, resume_text, jd_text):
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    start_input = {"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}

    with TestClient(interview_api.create_app()) as first:
        state = first.put(url, json=start_input).json()
        for _ in range(10):
            if state["phase"] in {"report", "done"}:
                break
            response = first.post(
                f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER}
            )
            assert response.status_code == 200, response.text
            state = response.json()
        assert state["phase"] == "done"

    with TestClient(interview_api.create_app()) as second:
        report = second.get(f"{url}/report/md")
        assert report.status_code == 200
        assert report.text.strip()


def test_restore_returns_404_when_state_missing(api_client):
    assert api_client.get(f"/api/interviews/{uuid4()}").status_code == 404


def test_restore_maps_state_read_failure_to_404(api_client, local_store, monkeypatch):
    def broken(_interview_id):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "load_state", broken)
    response = api_client.get(f"/api/interviews/{uuid4()}")
    assert response.status_code == 404
    assert "已结束或过期" in response.json()["detail"]


def test_restore_maps_corrupted_state_to_404(api_client, local_store, monkeypatch):
    monkeypatch.setattr(local_store, "load_state", lambda _id: {"session": {"broken": True}})

    def broken(_state):
        raise ValueError("状态损坏")

    monkeypatch.setattr(interview_api.InterviewSession, "from_state", broken)
    response = api_client.get(f"/api/interviews/{uuid4()}")
    assert response.status_code == 404


def test_restore_survives_log_read_failure(api_client, local_store, resume_text, jd_text, monkeypatch):
    """调用日志读不出来不影响会话恢复，只是少一份统计。"""
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"

    with TestClient(interview_api.create_app()) as first:
        assert first.put(
            url, json={"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}
        ).status_code == 200

    def broken(_interview_id):
        raise StoreError("日志表挂了")

    monkeypatch.setattr(local_store, "logs", broken)
    with TestClient(interview_api.create_app()) as second:
        response = second.get(url)
        assert response.status_code == 200
        assert response.json()["phase"] == "interview"


def test_end_interview_survives_state_cleanup_failure(api_client, local_store, resume_text, jd_text, monkeypatch):
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    assert api_client.put(
        url, json={"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}
    ).status_code == 200

    def broken(_interview_id):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "delete_state", broken)
    assert api_client.delete(url).status_code == 204


def test_end_interview_clears_persisted_state(api_client, resume_text, jd_text):
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    start_input = {"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}

    with TestClient(interview_api.create_app()) as first:
        assert first.put(url, json=start_input).status_code == 200
        assert first.delete(url).status_code == 204

    with TestClient(interview_api.create_app()) as second:
        assert second.get(url).status_code == 404


def test_history_maps_store_failure_to_503(api_client, local_store, monkeypatch):
    def broken(*_args, **_kwargs):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "history", broken)
    response = api_client.get("/api/history")
    assert response.status_code == 503
    assert "暂时不可用" in response.json()["detail"]


def test_write_failure_surfaces_storage_warning(
    api_client, local_store, monkeypatch, resume_text, jd_text
):
    def broken(*_args, **_kwargs):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "save_bundle", broken)
    url = f"/api/interviews/{uuid4()}"
    started = api_client.put(url, json={"resume": resume_text, "jd": jd_text})
    assert started.status_code == 200
    assert started.json()["storage_warning"]

    # 面试继续可用，且快照持续带出写入告警。
    again = api_client.get(url)
    assert again.status_code == 200
    assert again.json()["storage_warning"]
    assert again.json()["phase"] == "interview"


def test_stats_endpoint_aggregates_history(api_client, local_store):
    local_store.save_interview(InterviewRecord(id="a", phase="done", overall_score=4.0))
    local_store.save_interview(InterviewRecord(id="b", phase="report", overall_score=3.0))
    local_store.save_interview(InterviewRecord(id="c", phase="interview"))

    body = api_client.get("/api/stats?days=7").json()
    assert body["total"] == 3
    assert body["completed"] == 2
    assert body["completion_rate"] == round(2 / 3, 4)
    assert body["average_score"] == 3.5
    assert body["by_phase"] == {"done": 1, "report": 1, "interview": 1}
    assert body["window_days"] == 7
    assert len(body["by_day"]) == 7


def test_stats_maps_store_failure_to_503(api_client, local_store, monkeypatch):
    def broken(*_args, **_kwargs):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "stats", broken)
    response = api_client.get("/api/stats")
    assert response.status_code == 503
    assert "暂时不可用" in response.json()["detail"]


def _finish_interview(api_client, resume_text, jd_text):
    interview_id = str(uuid4())
    url = f"/api/interviews/{interview_id}"
    state = api_client.put(
        url, json={"resume": resume_text, "jd": jd_text, "industry": "互联网后端"}
    ).json()
    for _ in range(10):
        if state["phase"] in {"report", "done"}:
            break
        state = api_client.post(
            f"{url}/answers", json={"revision": state["revision"], "answer": ANSWER}
        ).json()
    assert state["phase"] == "done"
    return interview_id, url


def test_history_report_exports_without_memory_session(api_client, resume_text, jd_text):
    interview_id, _url = _finish_interview(api_client, resume_text, jd_text)

    report = api_client.get(f"/api/history/{interview_id}/report/md")
    assert report.status_code == 200
    assert "面试复盘报告" in report.text
    assert "attachment" in report.headers["content-disposition"]

    pdf = api_client.get(f"/api/history/{interview_id}/report/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")


def test_report_download_maps_render_failure_to_502(
    api_client, resume_text, jd_text, monkeypatch
):
    _interview_id, url = _finish_interview(api_client, resume_text, jd_text)

    def broken(_self, _report):
        raise RuntimeError("渲染器爆炸")

    monkeypatch.setattr(LocalTools, "render_report_md", broken)
    response = api_client.get(f"{url}/report/md")
    assert response.status_code == 502
    assert "导出失败" in response.json()["detail"]


def test_report_pdf_download_maps_render_failure_to_502(
    api_client, resume_text, jd_text, monkeypatch
):
    _interview_id, url = _finish_interview(api_client, resume_text, jd_text)

    def broken(_self, _report):
        raise RuntimeError("PDF 渲染器爆炸")

    monkeypatch.setattr(LocalTools, "render_report_pdf", broken)
    response = api_client.get(f"{url}/report/pdf")
    assert response.status_code == 502
    assert "导出失败" in response.json()["detail"]


def test_history_report_pdf_maps_render_failure_to_502(
    api_client, resume_text, jd_text, monkeypatch
):
    interview_id, _url = _finish_interview(api_client, resume_text, jd_text)

    def broken(_report):
        raise RuntimeError("PDF 渲染器爆炸")

    monkeypatch.setattr(interview_api.toolkit, "render_report_pdf_bytes", broken)
    response = api_client.get(f"/api/history/{interview_id}/report/pdf")
    assert response.status_code == 502
    assert "导出失败" in response.json()["detail"]


def test_history_delete_removes_record_and_session(api_client, resume_text, jd_text):
    interview_id, url = _finish_interview(api_client, resume_text, jd_text)

    assert api_client.delete(f"/api/history/{interview_id}").status_code == 204
    assert api_client.get(f"/api/history/{interview_id}").status_code == 404
    assert api_client.get(url).status_code == 404
    assert interview_id not in [item["id"] for item in api_client.get("/api/history").json()["items"]]
    # 再删一次是 404，便于调用方区分「删过了」和「删成功」。
    assert api_client.delete(f"/api/history/{interview_id}").status_code == 404


def test_history_report_missing_returns_404(api_client):
    assert api_client.get(f"/api/history/{uuid4()}/report/md").status_code == 404


def test_history_report_without_report_data_returns_409(api_client, local_store):
    interview_id = str(uuid4())
    local_store.save_interview(InterviewRecord(id=interview_id, phase="interview"))
    response = api_client.get(f"/api/history/{interview_id}/report/md")
    assert response.status_code == 409


def test_history_report_maps_store_failure_to_503(api_client, local_store, monkeypatch):
    def broken(_interview_id):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "find", broken)
    response = api_client.get(f"/api/history/{uuid4()}/report/md")
    assert response.status_code == 503
    assert "暂时不可用" in response.json()["detail"]


def test_history_report_maps_render_failure_to_502(
    api_client, resume_text, jd_text, monkeypatch
):
    interview_id, _url = _finish_interview(api_client, resume_text, jd_text)

    def broken(_report):
        raise RuntimeError("渲染器爆炸")

    monkeypatch.setattr(interview_api.toolkit, "render_report_md", broken)
    response = api_client.get(f"/api/history/{interview_id}/report/md")
    assert response.status_code == 502
    assert "导出失败" in response.json()["detail"]


def test_history_delete_maps_store_failure_to_503(api_client, local_store, monkeypatch):
    def broken(_interview_id):
        raise StoreError("数据库挂了")

    monkeypatch.setattr(local_store, "delete", broken)
    response = api_client.delete(f"/api/history/{uuid4()}")
    assert response.status_code == 503
    assert "暂时不可用" in response.json()["detail"]


def test_oversized_request_body_returns_413(api_client, monkeypatch):
    monkeypatch.setattr(interview_api, "MAX_REQUEST_BYTES", 100)
    response = api_client.put(
        f"/api/interviews/{uuid4()}",
        content=b"x" * 200,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_request_within_size_limit_is_not_rejected(api_client, monkeypatch):
    monkeypatch.setattr(interview_api, "MAX_REQUEST_BYTES", 100)
    response = api_client.put(
        f"/api/interviews/{uuid4()}",
        content=b"{}",
        headers={"Content-Type": "application/json"},
    )
    # 体积检查放行，交由参数校验返回 422，而不是 413。
    assert response.status_code == 422


def test_rate_limit_returns_429_with_retry_after(monkeypatch, fake_llm):
    config = LLMConfig("https://api.deepseek.com/v1", "fixture-api-key", "test-model", use_mcp=False)
    monkeypatch.setattr(interview_api, "load_config", lambda: config)
    monkeypatch.setattr(interview_api, "LLMClient", lambda _: fake_llm)
    monkeypatch.setattr(fake_llm, "close", lambda: None, raising=False)
    monkeypatch.setattr(
        interview_api, "load_rate_limit_config", lambda: RateLimitConfig(per_minute=60, burst=1)
    )
    with TestClient(interview_api.create_app()) as client:
        assert client.get("/api/history").status_code == 200
        blocked = client.get("/api/history")
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"]
        # 题库是公开元数据，不占用配额，仍可正常访问。
        assert client.get("/api/questions").status_code == 200
