from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from streamlit.runtime import Runtime

import interview_api
from agent.config import LLMConfig, VoiceConfig
from agent.state import FinalReport, TurnDecision
from tests.fakes import make_question, make_score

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
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["phase"] == "interview"
    assert item["total_questions"] == 6
    assert item["answered"] == 0
