"""持久化层的单元测试：Turso 的 HTTP 交互全部打桩。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from agent.config import StoreConfig
from agent.persistence import persist_session
from agent.store import (
    AnswerRecord,
    InterviewRecord,
    MemoryStore,
    NullStore,
    StoreError,
    TursoStore,
    build_store,
    decode,
    encode,
    statement,
)


class FakeResponse:
    def __init__(self, status_code: int = 200, body: dict | None = None, text: str = "") -> None:
        self.status_code = status_code
        self._body = body
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body


@pytest.fixture(autouse=True)
def _session_post_goes_through_requests(monkeypatch):
    """生产代码复用 ``requests.Session``；测试仍通过 monkeypatch ``requests.post`` 打桩。"""
    import requests

    monkeypatch.setattr(
        requests.Session,
        "post",
        lambda self, *args, **kwargs: requests.post(*args, **kwargs),
    )


def ok_result(rows: list[list[dict]] | None = None) -> dict:
    return {
        "results": [
            {"type": "ok", "response": {"type": "execute", "result": {"rows": rows or []}}},
            {"type": "ok", "response": {"type": "close"}},
        ]
    }


def test_encode_covers_supported_types():
    assert encode(None) == {"type": "null"}
    assert encode(True) == {"type": "integer", "value": "1"}
    assert encode(7) == {"type": "integer", "value": "7"}
    assert encode(1.5) == {"type": "real", "value": "1.5"}
    assert encode(b"hi")["type"] == "blob"
    assert encode("文本") == {"type": "text", "value": "文本"}


def test_decode_roundtrip():
    assert decode(encode(3)) == 3
    assert decode(encode(2.5)) == 2.5
    assert decode(encode("x")) == "x"
    assert decode(None) is None


def test_statement_wraps_args():
    assert statement("select ?", (1, "a"))["args"] == [
        {"type": "integer", "value": "1"},
        {"type": "text", "value": "a"},
    ]


def test_memory_store_upserts_and_keeps_created_at():
    store = MemoryStore()
    store.save_interview(InterviewRecord(id="a", phase="interview", created_at="t0", updated_at="t0"))
    store.save_interview(InterviewRecord(id="a", phase="report", created_at="t1", updated_at="t1"))
    [item] = store.history()
    assert item["phase"] == "report"
    assert item["created_at"] == "t0"
    assert item["updated_at"] == "t1"


def test_memory_store_sorts_history_and_honours_limit():
    store = MemoryStore()
    for index in range(3):
        store.save_interview(InterviewRecord(id=str(index), created_at=f"2026-12-0{index + 1}"))
    assert [item["id"] for item in store.history(limit=2)] == ["2", "1"]
    assert len(store.history()) == 3


def test_history_orders_by_created_at_not_updated_at():
    # D4：后台显示「开始时间」，排序也必须按 created_at，避免看起来像排错了。
    store = MemoryStore()
    store.save_interview(InterviewRecord(
        id="old-but-active", created_at="2026-12-01T00:00:00+00:00",
        updated_at="2026-12-09T23:00:00+00:00",
    ))
    store.save_interview(InterviewRecord(
        id="new", created_at="2026-12-08T00:00:00+00:00",
        updated_at="2026-12-08T00:00:00+00:00",
    ))
    assert [item["id"] for item in store.history()] == ["new", "old-but-active"]


def test_memory_store_paginates_and_filters_history():
    store = MemoryStore()
    for index in range(60):
        store.save_interview(InterviewRecord(
            id=f"i{index:02d}",
            industry="互联网后端" if index % 2 else "通用",
            phase="done" if index < 30 else "interview",
            created_at=f"2026-12-09T00:{index:02d}:00+00:00",
        ))

    page = store.history(limit=10, offset=50)
    assert [item["id"] for item in page] == [
        f"i{index:02d}" for index in range(9, -1, -1)
    ]
    assert store.count() == 60
    assert store.count(industry="通用") == 30
    assert store.count(phase="done") == 30
    assert store.count(industry="通用", phase="done") == 15

    filtered = store.history(limit=5, industry="互联网后端")
    assert len(filtered) == 5
    assert all(item["industry"] == "互联网后端" for item in filtered)
    assert store.history(limit=5, offset=100) == []


def test_memory_store_keeps_answers_per_interview():
    store = MemoryStore()
    store.save_answer(AnswerRecord(interview_id="a", index=1, score=4))
    store.save_answer(AnswerRecord(interview_id="a", index=0, score=2))
    store.save_answer(AnswerRecord(interview_id="b", index=0, score=5))
    assert [record.index for record in store.records("a")] == [0, 1]
    assert len(store.records("b")) == 1


def test_memory_store_finds_interview_and_answers():
    store = MemoryStore()
    store.save_interview(InterviewRecord(id="a", role="后端开发", industry="互联网后端"))
    store.save_answer(AnswerRecord(
        interview_id="a", index=1, question="第二题", answer="回答二", score=4, is_followup=True,
    ))
    store.save_answer(AnswerRecord(
        interview_id="a", index=0, question="第一题", answer="回答一", score=3,
    ))

    item = store.find("a")
    assert item is not None
    assert item["role"] == "后端开发"
    assert item["industry"] == "互联网后端"
    assert store.find("missing") is None

    answers = store.answers("a")
    assert [answer["index"] for answer in answers] == [0, 1]
    assert answers[0]["question"] == "第一题"
    assert answers[1]["is_followup"] is True
    assert store.answers("missing") == []


def test_null_store_is_a_no_op():
    store = NullStore()
    store.save_interview(InterviewRecord(id="a"))
    store.save_answer(AnswerRecord(interview_id="a", index=0))
    assert store.history() == []
    assert store.history(10, 0, industry="通用", phase="done") == []
    assert store.count() == 0
    assert store.find("a") is None
    assert store.answers("a") == []
    assert store.name == "none"
    assert store.close() is None


def test_decode_passes_through_non_pipeline_cells():
    assert decode("plain") == "plain"
    assert decode(3) == 3


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("libsql://db-org.turso.io", "https://db-org.turso.io/v2/pipeline"),
        ("https://db-org.turso.io/", "https://db-org.turso.io/v2/pipeline"),
        ("https://db-org.turso.io/v2/pipeline", "https://db-org.turso.io/v2/pipeline"),
    ],
)
def test_turso_endpoint_normalises_scheme(url, expected):
    assert TursoStore(url, "tok").endpoint() == expected


def test_turso_execute_posts_pipeline(monkeypatch):
    captured = {}

    def fake_post(url, data=None, headers=None, timeout=None):
        captured.update(url=url, data=data, headers=headers, timeout=timeout)
        return FakeResponse(body=ok_result([[{"type": "integer", "value": "1"}]]))

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("libsql://db-org.turso.io", "tok")
    [result] = store.execute([statement("select 1")])
    assert result["rows"] == [[{"type": "integer", "value": "1"}]]
    assert captured["url"] == "https://db-org.turso.io/v2/pipeline"
    assert captured["headers"]["Authorization"].endswith("tok")


def test_turso_execute_turns_vendor_error_into_store_error(monkeypatch):
    body = {"results": [{"type": "error", "error": {"message": "bad sql"}}]}
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=body))
    with pytest.raises(StoreError, match="bad sql"):
        TursoStore("https://db.turso.io", "tok").execute([statement("select 1")])


def test_turso_execute_reports_http_and_network_errors(monkeypatch):
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(status_code=401))
    with pytest.raises(StoreError, match="HTTP 401"):
        TursoStore("https://db.turso.io", "tok").execute([statement("select 1")])

    class Boom(Exception):
        pass

    import requests

    def raise_error(*_a, **_k):
        raise requests.RequestException("offline")

    monkeypatch.setattr("requests.post", raise_error)
    with pytest.raises(StoreError, match="无法连接 Turso"):
        TursoStore("https://db.turso.io", "tok").execute([statement("select 1")])


def test_turso_creates_schema_only_once(monkeypatch):
    calls = []

    def fake_post(*_a, **_k):
        calls.append(1)
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    store.save_interview(InterviewRecord(id="a"))
    store.save_interview(InterviewRecord(id="b"))
    assert len(calls) == 3  # 1 次建表 + 2 次 upsert


def test_turso_history_reads_rows(monkeypatch):
    row = [
        {"type": "text", "value": "a"},
        {"type": "text", "value": "t0"},
        {"type": "text", "value": "t1"},
        {"type": "text", "value": "后端"},
        {"type": "text", "value": "互联网后端"},
        {"type": "text", "value": "report"},
        {"type": "integer", "value": "6"},
        {"type": "integer", "value": "5"},
        {"type": "real", "value": "4.2"},
        {"type": "text", "value": "达标"},
    ]
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=ok_result([row])))
    [item] = TursoStore("https://db.turso.io", "tok").history(5)
    assert item["id"] == "a"
    assert item["answered"] == 5
    assert item["overall_score"] == 4.2


def test_turso_find_reads_single_interview(monkeypatch):
    payloads: list[dict] = []
    row = [
        {"type": "text", "value": "a"},
        {"type": "text", "value": "t0"},
        {"type": "text", "value": "t1"},
        {"type": "text", "value": "后端"},
        {"type": "text", "value": "互联网后端"},
        {"type": "text", "value": "report"},
        {"type": "integer", "value": "6"},
        {"type": "integer", "value": "5"},
        {"type": "real", "value": "4.2"},
        {"type": "text", "value": "达标"},
    ]

    def fake_post(_url, data=None, **_kwargs):
        payloads.append(json.loads(data))
        return FakeResponse(body=ok_result([row]))

    monkeypatch.setattr("requests.post", fake_post)
    item = TursoStore("https://db.turso.io", "tok").find("a")
    assert item is not None
    assert item["id"] == "a"
    assert item["overall_score"] == 4.2
    stmt = payloads[-1]["requests"][0]["stmt"]
    assert "where id = ?" in stmt["sql"]
    assert stmt["args"] == [{"type": "text", "value": "a"}]


def test_turso_find_returns_none_when_missing(monkeypatch):
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=ok_result()))
    assert TursoStore("https://db.turso.io", "tok").find("missing") is None


def test_turso_history_applies_filters_and_offset(monkeypatch):
    payloads: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        payloads.append(json.loads(data))
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    assert store.history(10, 20, industry="互联网后端", phase="done") == []
    stmt = payloads[-1]["requests"][0]["stmt"]
    assert "where industry = ? and phase = ?" in stmt["sql"]
    assert "order by created_at desc" in stmt["sql"]
    assert "limit ? offset ?" in stmt["sql"]
    assert stmt["args"] == [
        {"type": "text", "value": "互联网后端"},
        {"type": "text", "value": "done"},
        {"type": "integer", "value": "10"},
        {"type": "integer", "value": "20"},
    ]


def test_turso_count_reads_total(monkeypatch):
    payloads: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        payloads.append(json.loads(data))
        return FakeResponse(
            body=ok_result([[{"type": "integer", "value": "42"}]])
        )

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    assert store.count(industry="通用") == 42
    stmt = payloads[-1]["requests"][0]["stmt"]
    assert "select count(*) from interviews where industry = ?" in stmt["sql"]
    assert stmt["args"] == [{"type": "text", "value": "通用"}]


def test_turso_answers_reads_rows_in_order(monkeypatch):
    payloads: list[dict] = []
    row = [
        {"type": "integer", "value": "0"},
        {"type": "text", "value": "tech"},
        {"type": "text", "value": "问题"},
        {"type": "text", "value": "回答"},
        {"type": "integer", "value": "4"},
        {"type": "integer", "value": "1"},
    ]

    def fake_post(_url, data=None, **_kwargs):
        payloads.append(json.loads(data))
        return FakeResponse(body=ok_result([row]))

    monkeypatch.setattr("requests.post", fake_post)
    [answer] = TursoStore("https://db.turso.io", "tok").answers("a")
    assert answer["index"] == 0
    assert answer["agent"] == "tech"
    assert answer["score"] == 4
    assert answer["is_followup"] is True
    stmt = payloads[-1]["requests"][0]["stmt"]
    assert "from answers where interview_id = ?" in stmt["sql"]
    assert "order by turn_index asc" in stmt["sql"]


def test_build_store_degrades_without_configuration():
    assert isinstance(build_store(StoreConfig()), NullStore)
    assert isinstance(build_store(StoreConfig("https://db.turso.io", "tok")), TursoStore)


def test_turso_save_answer_uses_upsert_and_encodes_bool(monkeypatch):
    captured: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        captured.append(json.loads(data))
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    store.save_answer(
        AnswerRecord(
            interview_id="a", index=1, agent="tech", question="q",
            answer="a", score=4, is_followup=True,
        )
    )
    # 第一次是建表，第二次才是答案 upsert。
    assert len(captured) == 2
    stmt = captured[-1]["requests"][0]["stmt"]
    assert "insert into answers" in stmt["sql"]
    assert {"type": "integer", "value": "1"} in stmt["args"]
    assert {"type": "text", "value": "tech"} in stmt["args"]


def test_turso_rejects_unparseable_response(monkeypatch):
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=None, status_code=200))
    with pytest.raises(StoreError, match="无法解析"):
        TursoStore("https://db.turso.io", "tok").execute([statement("select 1")])


def test_turso_close_is_a_no_op(monkeypatch):
    assert TursoStore("https://db.turso.io", "tok").close() is None


def test_turso_ensure_is_idempotent(monkeypatch):
    calls = []

    def fake_post(*_a, **_k):
        calls.append(1)
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    store.ensure()
    store.ensure()
    assert len(calls) == 1


def test_memory_store_saves_and_loads_session_state():
    store = MemoryStore()
    state = {"revision": 2, "created_at": "t0", "session": {"phase": "interview", "turns": []}}
    store.save_state("a", state)
    loaded = store.load_state("a")
    assert loaded == state
    # 返回的是副本，外部改动不影响存储内容。
    loaded["revision"] = 99
    assert store.load_state("a")["revision"] == 2
    store.delete_state("a")
    assert store.load_state("a") is None


def test_null_store_session_state_is_a_no_op():
    store = NullStore()
    store.save_state("a", {"revision": 1})
    assert store.load_state("a") is None
    assert store.delete_state("a") is None


def test_turso_state_roundtrip_sql(monkeypatch):
    calls: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        calls.append(json.loads(data))
        return FakeResponse(
            body=ok_result([[{"type": "text", "value": '{"revision": 3}'}]])
        )

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    store.save_state("a", {"revision": 3})
    upsert = calls[-1]["requests"][0]["stmt"]
    assert "insert into session_states" in upsert["sql"]
    assert upsert["args"][0] == {"type": "text", "value": "a"}
    assert json.loads(upsert["args"][1]["value"]) == {"revision": 3}

    assert store.load_state("a") == {"revision": 3}
    assert "select state from session_states" in calls[-1]["requests"][0]["stmt"]["sql"]

    store.delete_state("a")
    assert "delete from session_states" in calls[-1]["requests"][0]["stmt"]["sql"]


def test_turso_load_state_raises_on_corrupt_json(monkeypatch):
    monkeypatch.setattr(
        "requests.post",
        lambda *a, **k: FakeResponse(body=ok_result([[{"type": "text", "value": "not-json"}]])),
    )
    with pytest.raises(StoreError):
        TursoStore("https://db.turso.io", "tok").load_state("a")


def _fake_session(turns: int) -> SimpleNamespace:
    """persist_session 只需要这些字段，用轻量对象即可。"""
    records = [
        SimpleNamespace(agent="tech", question=f"q{index}", answer=f"a{index}",
                        score=SimpleNamespace(overall=index), is_followup=False)
        for index in range(turns)
    ]
    return SimpleNamespace(
        report_data={"overall_score": 4, "verdict": "ok"},
        turns=records,
        role_title="后端开发",
        industry="互联网后端",
        phase=SimpleNamespace(value="interview"),
        plan=SimpleNamespace(slots=list(range(6))),
        resume_text="简历",
        jd_text="JD",
        to_state=lambda: {"phase": "interview"},
    )


class RecordingStore:
    name = "recording"

    def __init__(self) -> None:
        self.bundles: list[tuple] = []

    def save_bundle(self, interview, answers, state, logs=None) -> None:
        self.bundles.append((interview, answers, state, logs))


def test_persist_session_only_writes_new_turns():
    store = RecordingStore()
    session = _fake_session(3)

    written = persist_session(
        store, "a", session, created_at="t0", revision=3, persisted_turns=1
    )
    assert written == 3
    [_interview, answers, state, _logs] = store.bundles[0]
    assert [record.index for record in answers] == [1, 2]
    assert state["revision"] == 3

    # 没有新轮次时只刷新摘要与状态，不再重写答案。
    written = persist_session(
        store, "a", session, created_at="t0", revision=3, persisted_turns=3
    )
    assert written == 3
    assert store.bundles[1][1] == []


def test_persist_session_forwards_call_logs():
    store = RecordingStore()
    logs = {"summary": {"llm_calls": 2, "tool_calls": 1, "llm_errors": 0}, "events": [{"kind": "llm"}]}
    persist_session(
        store, "a", _fake_session(1), created_at="t0", revision=1, logs=logs
    )
    assert store.bundles[0][3] == logs


def test_persist_session_keeps_progress_when_write_fails():
    class BrokenStore:
        name = "broken"

        def save_bundle(self, interview, answers, state, logs=None) -> None:
            raise StoreError("写入失败")

    warnings: list[str] = []
    written = persist_session(
        BrokenStore(), "a", _fake_session(3), created_at="t0", persisted_turns=1,
        on_error=warnings.append,
    )
    # 失败时不推进轮次计数，下次会重写这批答案。
    assert written == 1
    assert warnings and "无法保存" in warnings[0]


def test_memory_store_save_bundle_is_consistent():
    store = MemoryStore()
    store.save_bundle(
        InterviewRecord(id="a", role="后端开发", created_at="t0"),
        [AnswerRecord(interview_id="a", index=0, answer="一"),
         AnswerRecord(interview_id="a", index=1, answer="二")],
        {"revision": 2},
    )
    assert store.find("a")["role"] == "后端开发"
    assert [item["index"] for item in store.answers("a")] == [0, 1]
    assert store.load_state("a") == {"revision": 2}


def test_turso_save_bundle_uses_single_pipeline(monkeypatch):
    calls: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        calls.append(json.loads(data))
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    store.save_bundle(
        InterviewRecord(id="a", created_at="t0"),
        [AnswerRecord(interview_id="a", index=0, answer="一"),
         AnswerRecord(interview_id="a", index=1, answer="二")],
        {"revision": 2},
    )
    # 一次建表 + 一次批量写入，答案条数不影响 HTTP 请求数。
    assert len(calls) == 2
    statements = [item["stmt"] for item in calls[-1]["requests"] if "stmt" in item]
    assert statements[0]["sql"].strip().lower() == "begin"
    assert "insert into interviews" in statements[1]["sql"]
    assert [s["sql"].count("insert into answers") for s in statements] == [0, 0, 1, 1, 0, 0]
    assert "insert into session_states" in statements[-2]["sql"]
    assert statements[-1]["sql"].strip().lower() == "commit"


def test_build_store_warns_on_partial_configuration(caplog):
    with caplog.at_level(logging.WARNING):
        store = build_store(StoreConfig("https://db.turso.io", ""))
    assert isinstance(store, NullStore)
    assert "配置不完整" in caplog.text


def test_memory_store_stats_aggregates():
    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)
    store = MemoryStore()
    store.save_interview(InterviewRecord(
        id="a", phase="done", overall_score=4.0,
        created_at=f"{today.isoformat()}T01:00:00+00:00",
    ))
    store.save_interview(InterviewRecord(
        id="b", phase="report", overall_score=3.0,
        created_at=f"{today.isoformat()}T02:00:00+00:00",
    ))
    store.save_interview(InterviewRecord(
        id="c", phase="interview",
        created_at=f"{yesterday.isoformat()}T02:00:00+00:00",
    ))

    stats = store.stats(7)
    assert stats["total"] == 3
    assert stats["completed"] == 2
    assert stats["completion_rate"] == round(2 / 3, 4)
    assert stats["average_score"] == 3.5
    assert stats["by_phase"] == {"done": 1, "report": 1, "interview": 1}
    assert len(stats["by_day"]) == 7
    assert stats["by_day"][-1] == {"date": today.isoformat(), "count": 2}
    assert stats["by_day"][-2] == {"date": yesterday.isoformat(), "count": 1}


def test_null_store_stats_is_empty():
    stats = NullStore().stats()
    assert stats["total"] == 0
    assert stats["completed"] == 0
    assert stats["completion_rate"] == 0.0
    assert stats["average_score"] is None
    assert len(stats["by_day"]) == 7


def test_turso_stats_uses_single_pipeline(monkeypatch):
    def cell(kind, value):
        return {"type": kind, "value": value}

    body = {"results": [
        {"type": "ok", "response": {"type": "execute", "result": {"rows": [[
            cell("integer", "3"), cell("real", "3.5"),
        ]]}}},
        {"type": "ok", "response": {"type": "execute", "result": {"rows": [
            [cell("text", "done"), cell("integer", "2")],
            [cell("text", "interview"), cell("integer", "1")],
        ]}}},
        {"type": "ok", "response": {"type": "execute", "result": {"rows": [
            [cell("text", "2026-12-10"), cell("integer", "2")],
        ]}}},
        {"type": "ok", "response": {"type": "close"}},
    ]}
    calls: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        calls.append(json.loads(data))
        return FakeResponse(body=body)

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    stats = store.stats(7)
    # D10：只读聚合不再先建表，三个聚合语句仍在同一个 pipeline 里，只发一次请求。
    assert len(calls) == 1
    assert len(calls[-1]["requests"]) == 4  # 3 条聚合 + close
    assert stats["total"] == 3
    assert stats["completed"] == 2
    assert stats["average_score"] == 3.5
    assert stats["by_phase"] == {"done": 2, "interview": 1}


def test_memory_store_logs_roundtrip_and_delete():
    store = MemoryStore()
    logs = {"summary": {"llm_calls": 3, "tool_calls": 2, "llm_errors": 1}, "events": [{"kind": "tool"}]}
    store.save_bundle(
        InterviewRecord(id="a"),
        [AnswerRecord(interview_id="a", index=0, answer="一")],
        {"revision": 1},
        logs,
    )
    assert store.logs("a") == logs
    assert store.delete("a") is True
    assert store.logs("a") is None


def test_null_store_logs_is_none():
    assert NullStore().logs("a") is None


def test_turso_save_bundle_writes_logs_in_same_pipeline(monkeypatch):
    calls: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        calls.append(json.loads(data))
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    store.save_bundle(
        InterviewRecord(id="a", created_at="t0"),
        [],
        {"revision": 1},
        {"summary": {"llm_calls": 1}, "events": []},
    )
    statements = [item["stmt"]["sql"] for item in calls[-1]["requests"] if "stmt" in item]
    assert statements[0].strip().lower() == "begin"
    assert "insert into session_logs" in statements[-2]
    assert statements[-1].strip().lower() == "commit"


def test_turso_logs_reads_persisted_summary_and_events(monkeypatch):
    row = [
        {"type": "text", "value": json.dumps({"llm_calls": 2, "tool_calls": 1, "llm_errors": 0})},
        {"type": "text", "value": json.dumps([{"kind": "llm", "message": "ok"}])},
    ]
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=ok_result([row])))
    store = TursoStore("https://db.turso.io", "tok")
    logs = store.logs("a")
    assert logs["summary"]["llm_calls"] == 2
    assert logs["events"][0]["kind"] == "llm"


def test_turso_logs_missing_returns_none(monkeypatch):
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=ok_result([])))
    assert TursoStore("https://db.turso.io", "tok").logs("a") is None


def test_memory_store_delete_removes_all_parts():
    store = MemoryStore()
    store.save_bundle(
        InterviewRecord(id="a"),
        [AnswerRecord(interview_id="a", index=0, answer="一")],
        {"revision": 1},
    )
    store.save_interview(InterviewRecord(id="b"))

    assert store.delete("a") is True
    assert store.find("a") is None
    assert store.answers("a") == []
    assert store.load_state("a") is None
    assert store.find("b") is not None
    assert store.delete("a") is False


def test_null_store_delete_is_false():
    assert NullStore().delete("a") is False


def test_turso_delete_clears_related_tables(monkeypatch):
    def ok(rows=None):
        return {"type": "ok", "response": {"type": "execute", "result": {"rows": rows or []}}}

    body = {"results": [
        ok(), ok([[{"type": "integer", "value": "1"}]]),
        ok(), ok(), ok(), ok(), ok(),
        {"type": "ok", "response": {"type": "close"}},
    ]}
    calls: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        calls.append(json.loads(data))
        return FakeResponse(body=body)

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    assert store.delete("a") is True
    statements = [item["stmt"]["sql"] for item in calls[-1]["requests"] if "stmt" in item]
    assert statements[0].strip().lower() == "begin"
    assert "delete from answers" in statements[2]
    assert "delete from session_states" in statements[3]
    assert "delete from session_logs" in statements[4]
    assert "delete from interviews" in statements[5]
    assert statements[-1].strip().lower() == "commit"


def test_turso_reuses_one_http_session_and_closes_it():
    store = TursoStore("https://db.turso.io", "tok")
    first = store.session()
    assert store.session() is first
    store.close()
    assert store._session is None


def test_turso_retries_transient_network_error(monkeypatch):
    import requests

    store = TursoStore("https://db.turso.io", "tok", backoff=0)
    calls: list[int] = []

    def flaky(*_args, **_kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise requests.RequestException("blip")
        return FakeResponse(body=ok_result())

    monkeypatch.setattr(store.session(), "post", flaky)
    [result] = store.execute([statement("select 1")])
    assert result["rows"] == []
    assert len(calls) == 2


def test_turso_retries_server_error_then_succeeds(monkeypatch):
    store = TursoStore("https://db.turso.io", "tok", backoff=0)
    responses = [FakeResponse(status_code=503), FakeResponse(body=ok_result())]
    calls: list[int] = []

    def flaky(*_args, **_kwargs):
        calls.append(1)
        return responses.pop(0)

    monkeypatch.setattr(store.session(), "post", flaky)
    store.execute([statement("select 1")])
    assert len(calls) == 2


def test_turso_gives_up_after_retries_and_honours_no_retry(monkeypatch):
    import requests

    store = TursoStore("https://db.turso.io", "tok", retries=2, backoff=0)
    calls: list[int] = []

    def offline(*_args, **_kwargs):
        calls.append(1)
        raise requests.RequestException("offline")

    monkeypatch.setattr(store.session(), "post", offline)
    with pytest.raises(StoreError, match="无法连接 Turso"):
        store.execute([statement("select 1")])
    assert len(calls) == 3

    calls.clear()
    with pytest.raises(StoreError, match="无法连接 Turso"):
        store.execute([statement("select 1")], retry=False)
    assert len(calls) == 1


def test_turso_reads_do_not_create_schema(monkeypatch):
    payloads: list[dict] = []

    def fake_post(_url, data=None, **_kwargs):
        payloads.append(json.loads(data))
        return FakeResponse(body=ok_result())

    monkeypatch.setattr("requests.post", fake_post)
    store = TursoStore("https://db.turso.io", "tok")
    assert store.history() == []
    assert len(payloads) == 1
    statements = [
        item["stmt"]["sql"].lower()
        for item in payloads[0]["requests"]
        if "stmt" in item
    ]
    assert statements and all("create table" not in sql for sql in statements)


def test_turso_read_of_missing_table_is_empty(monkeypatch):
    body = {"results": [{"type": "error", "error": {"message": "no such table: interviews"}}]}
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=body))
    store = TursoStore("https://db.turso.io", "tok")

    assert store.history() == []
    assert store.count() == 0
    assert store.find("a") is None
    assert store.answers("a") == []
    assert store.load_state("a") is None
    assert store.stats()["total"] == 0


def test_turso_read_works_on_readonly_database(monkeypatch):
    """只读账号/实例：读历史不建表，因此不会被写权限挡住。"""
    body = ok_result([[{"type": "integer", "value": "7"}]])

    def deny_schema(_url, data=None, **_kwargs):
        payload = json.loads(data)
        if any(
            "create table" in item["stmt"]["sql"].lower()
            for item in payload["requests"]
            if "stmt" in item
        ):
            return FakeResponse(
                body={"results": [{"type": "error", "error": {"message": "readonly"}}]}
            )
        return FakeResponse(body=body)

    monkeypatch.setattr("requests.post", deny_schema)
    store = TursoStore("https://db.turso.io", "tok")
    assert store.count() == 7


def test_turso_read_reraises_real_store_errors(monkeypatch):
    """只读路径只吞「表还没建」，鉴权或网络错误必须继续上抛。"""
    body = {"results": [{"type": "error", "error": {"message": "unauthorized"}}]}
    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse(body=body))
    with pytest.raises(StoreError, match="unauthorized"):
        TursoStore("https://db.turso.io", "tok").history()


def test_turso_ensure_skips_schema_when_another_thread_won(monkeypatch):
    """拿到锁后发现别的线程已建好表，不应再发一次建表请求。"""
    monkeypatch.setattr("requests.post", lambda *a, **k: pytest.fail("不应再次建表"))
    store = TursoStore("https://db.turso.io", "tok")

    class RacingLock:
        def __enter__(self):
            store._ready = True
            return self

        def __exit__(self, *_exc):
            return False

    store._lock = RacingLock()
    store.ensure()
    assert store._ready


def test_turso_execute_without_attempts_reports_network_error(monkeypatch):
    """重试次数被配成负数时循环一次都不跑，也要给出可读错误而不是 None。"""
    monkeypatch.setattr("requests.post", lambda *a, **k: pytest.fail("不应发请求"))
    with pytest.raises(StoreError, match="无法连接 Turso"):
        TursoStore("https://db.turso.io", "tok", retries=-1).execute([statement("select 1")])


def test_turso_load_state_treats_empty_value_as_missing(monkeypatch):
    monkeypatch.setattr(
        "requests.post",
        lambda *a, **k: FakeResponse(body=ok_result([[{"type": "text", "value": ""}]])),
    )
    assert TursoStore("https://db.turso.io", "tok").load_state("a") is None


def test_null_store_save_bundle_is_a_no_op():
    assert NullStore().save_bundle(InterviewRecord(id="a"), [], {}, None) is None
