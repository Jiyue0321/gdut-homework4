"""面试记录的持久化层：Turso（libSQL over HTTPS）/ 内存 / 关闭三档实现。

为什么不用 SQLite：Streamlit Community Cloud 的容器文件系统重启即重置，
写进去等于没写；而本地跑 SQLite 又会让「本地与线上行为不一致」。

为什么不用 libsql 官方 Python SDK：它是原生扩展，社区云没有对应 wheel。
Turso 的 HTTP pipeline（``POST /v2/pipeline``）只依赖 ``requests``，部署零负担。
"""

from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any, Iterable, Protocol

from agent.config import StoreConfig, load_store_config

logger = logging.getLogger(__name__)

SCHEMA = (
    """
    create table if not exists interviews (
        id text primary key,
        created_at text not null,
        updated_at text not null,
        role text not null default '',
        industry text not null default '',
        phase text not null default '',
        total_questions integer not null default 0,
        answered integer not null default 0,
        overall_score real,
        verdict text not null default '',
        resume_chars integer not null default 0,
        jd_chars integer not null default 0
    )
    """,
    """
    create table if not exists answers (
        interview_id text not null,
        turn_index integer not null,
        agent text not null default '',
        question text not null default '',
        answer text not null default '',
        score integer not null default 0,
        is_followup integer not null default 0,
        primary key (interview_id, turn_index)
    )
    """,
    """
    create table if not exists session_states (
        interview_id text primary key,
        state text not null,
        updated_at text not null
    )
    """,
    """
    create table if not exists session_logs (
        interview_id text primary key,
        updated_at text not null,
        summary text not null,
        events text not null
    )
    """,
)

HISTORY_COLUMNS = (
    "id", "created_at", "updated_at", "role", "industry",
    "phase", "total_questions", "answered", "overall_score", "verdict",
)
ANSWER_COLUMNS = (
    "turn_index", "agent", "question", "answer", "score", "is_followup",
)
COMPLETED_PHASES = ("report", "done")
# 可安全重试的 HTTP 状态：限流与 Turso 侧的临时故障。
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
# Turso 在表还没建出来时返回的文案；只读查询据此按「没有数据」处理。
MISSING_TABLE_HINT = "no such table"


class StoreError(RuntimeError):
    """持久化失败；调用方负责降级，不能影响面试主流程。"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class InterviewRecord:
    id: str
    role: str = ""
    industry: str = ""
    phase: str = ""
    total_questions: int = 0
    answered: int = 0
    overall_score: float | None = None
    verdict: str = ""
    resume_chars: int = 0
    jd_chars: int = 0
    created_at: str = field(default_factory=now)
    updated_at: str = field(default_factory=now)


@dataclass(frozen=True)
class AnswerRecord:
    interview_id: str
    index: int
    agent: str = ""
    question: str = ""
    answer: str = ""
    score: int = 0
    is_followup: bool = False


class Store(Protocol):
    name: str

    def save_interview(self, record: InterviewRecord) -> None: ...
    def save_answer(self, record: AnswerRecord) -> None: ...
    def save_bundle(
        self,
        interview: InterviewRecord,
        answers: list[AnswerRecord],
        state: dict[str, Any],
        logs: dict[str, Any] | None = None,
    ) -> None: ...
    def history(
        self,
        limit: int = 20,
        offset: int = 0,
        *,
        industry: str | None = None,
        phase: str | None = None,
    ) -> list[dict[str, Any]]: ...
    def count(self, *, industry: str | None = None, phase: str | None = None) -> int: ...
    def stats(self, days: int = 7) -> dict[str, Any]: ...
    def find(self, interview_id: str) -> dict[str, Any] | None: ...
    def answers(self, interview_id: str) -> list[dict[str, Any]]: ...
    def delete(self, interview_id: str) -> bool: ...
    def save_state(self, interview_id: str, state: dict[str, Any]) -> None: ...
    def load_state(self, interview_id: str) -> dict[str, Any] | None: ...
    def delete_state(self, interview_id: str) -> None: ...
    def logs(self, interview_id: str) -> dict[str, Any] | None: ...
    def close(self) -> None: ...


def where_clause(
    industry: str | None = None, phase: str | None = None
) -> tuple[str, list[Any]]:
    """拼出固定的过滤条件；列名写死，值一律走参数，避免拼接注入。"""
    clauses: list[str] = []
    args: list[Any] = []
    if industry:
        clauses.append("industry = ?")
        args.append(industry)
    if phase:
        clauses.append("phase = ?")
        args.append(phase)
    return (f" where {' and '.join(clauses)}" if clauses else "", args)


def summary(record: InterviewRecord) -> dict[str, Any]:
    """历史列表与详情共用的摘要结构，避免两处字段漂移。"""
    return {
        "id": record.id,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "role": record.role,
        "industry": record.industry,
        "phase": record.phase,
        "total_questions": record.total_questions,
        "answered": record.answered,
        "overall_score": record.overall_score,
        "verdict": record.verdict,
    }


def day_window(days: int) -> list[str]:
    """返回从最早到今天的连续日期（UTC），用于补齐趋势里的空白天。"""
    today = datetime.now(timezone.utc).date()
    return [
        (today - timedelta(days=offset)).isoformat()
        for offset in range(days - 1, -1, -1)
    ]


def stats_payload(
    total: int,
    scores: Iterable[float],
    phases: dict[str, int],
    daily: dict[str, int],
    days: int,
) -> dict[str, Any]:
    """把各存储层的原始计数整理成 /api/stats 的统一响应。"""
    scores = list(scores)
    completed = sum(phases.get(phase, 0) for phase in COMPLETED_PHASES)
    return {
        "total": total,
        "completed": completed,
        "completion_rate": round(completed / total, 4) if total else 0.0,
        "average_score": round(sum(scores) / len(scores), 2) if scores else None,
        "by_phase": dict(phases),
        "by_day": [
            {"date": day, "count": daily.get(day, 0)}
            for day in day_window(days)
        ],
        "window_days": days,
    }


class NullStore:
    """未配置 Turso 时的默认实现：只保证接口可用。"""

    name = "none"

    def save_interview(self, record: InterviewRecord) -> None:
        return None

    def save_answer(self, record: AnswerRecord) -> None:
        return None

    def save_bundle(
        self,
        interview: InterviewRecord,
        answers: list[AnswerRecord],
        state: dict[str, Any],
        logs: dict[str, Any] | None = None,
    ) -> None:
        return None

    def history(
        self,
        limit: int = 20,
        offset: int = 0,
        *,
        industry: str | None = None,
        phase: str | None = None,
    ) -> list[dict[str, Any]]:
        return []

    def count(self, *, industry: str | None = None, phase: str | None = None) -> int:
        return 0

    def stats(self, days: int = 7) -> dict[str, Any]:
        return stats_payload(0, [], {}, {}, days)

    def find(self, interview_id: str) -> dict[str, Any] | None:
        return None

    def answers(self, interview_id: str) -> list[dict[str, Any]]:
        return []

    def delete(self, interview_id: str) -> bool:
        return False

    def save_state(self, interview_id: str, state: dict[str, Any]) -> None:
        return None

    def load_state(self, interview_id: str) -> dict[str, Any] | None:
        return None

    def delete_state(self, interview_id: str) -> None:
        return None

    def logs(self, interview_id: str) -> dict[str, Any] | None:
        return None

    def close(self) -> None:
        return None


class MemoryStore:
    """进程内存储：本地演示与单元测试用，重启即清空。"""

    name = "memory"

    def __init__(self) -> None:
        self._interviews: dict[str, InterviewRecord] = {}
        self._answers: dict[tuple[str, int], AnswerRecord] = {}
        self._states: dict[str, dict[str, Any]] = {}
        self._logs: dict[str, dict[str, Any]] = {}
        self._lock = Lock()

    def save_interview(self, record: InterviewRecord) -> None:
        with self._lock:
            previous = self._interviews.get(record.id)
            if previous is not None:
                record = InterviewRecord(
                    **{**record.__dict__, "created_at": previous.created_at}
                )
            self._interviews[record.id] = record

    def save_answer(self, record: AnswerRecord) -> None:
        with self._lock:
            self._answers[(record.interview_id, record.index)] = record

    def save_bundle(
        self,
        interview: InterviewRecord,
        answers: list[AnswerRecord],
        state: dict[str, Any],
        logs: dict[str, Any] | None = None,
    ) -> None:
        """一次性写入摘要、本轮答案与会话状态；内存实现天然原子。"""
        with self._lock:
            previous = self._interviews.get(interview.id)
            if previous is not None:
                interview = InterviewRecord(
                    **{**interview.__dict__, "created_at": previous.created_at}
                )
            self._interviews[interview.id] = interview
            for record in answers:
                self._answers[(record.interview_id, record.index)] = record
            self._states[interview.id] = json.loads(json.dumps(state, ensure_ascii=False))
            if logs is not None:
                self._logs[interview.id] = json.loads(json.dumps(logs, ensure_ascii=False))

    def records(self, interview_id: str) -> list[AnswerRecord]:
        with self._lock:
            return [
                record for (identifier, _), record in sorted(self._answers.items())
                if identifier == interview_id
            ]

    def history(
        self,
        limit: int = 20,
        offset: int = 0,
        *,
        industry: str | None = None,
        phase: str | None = None,
    ) -> list[dict[str, Any]]:
        matching = self._matching(industry, phase)
        # 与后台表头「开始时间」保持一致：按面试开始时间倒序。
        ordered = sorted(matching, key=lambda item: (item.created_at, item.id), reverse=True)
        return [summary(item) for item in ordered[offset:offset + limit]]

    def count(self, *, industry: str | None = None, phase: str | None = None) -> int:
        return len(self._matching(industry, phase))

    def stats(self, days: int = 7) -> dict[str, Any]:
        with self._lock:
            records = list(self._interviews.values())
        phases: dict[str, int] = {}
        daily: dict[str, int] = {}
        scores: list[float] = []
        for record in records:
            phases[record.phase] = phases.get(record.phase, 0) + 1
            day = record.created_at[:10]
            daily[day] = daily.get(day, 0) + 1
            if record.overall_score is not None:
                scores.append(record.overall_score)
        return stats_payload(len(records), scores, phases, daily, days)

    def _matching(
        self, industry: str | None, phase: str | None
    ) -> list[InterviewRecord]:
        with self._lock:
            values = list(self._interviews.values())
        return [
            item for item in values
            if (not industry or item.industry == industry)
            and (not phase or item.phase == phase)
        ]

    def find(self, interview_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._interviews.get(interview_id)
        return summary(record) if record is not None else None

    def answers(self, interview_id: str) -> list[dict[str, Any]]:
        return [
            {
                "index": record.index,
                "agent": record.agent,
                "question": record.question,
                "answer": record.answer,
                "score": record.score,
                "is_followup": record.is_followup,
            }
            for record in self.records(interview_id)
        ]

    def delete(self, interview_id: str) -> bool:
        with self._lock:
            existed = self._interviews.pop(interview_id, None) is not None
            for key in [
                key for key in self._answers if key[0] == interview_id
            ]:
                self._answers.pop(key, None)
            self._states.pop(interview_id, None)
            self._logs.pop(interview_id, None)
        return existed

    def save_state(self, interview_id: str, state: dict[str, Any]) -> None:
        with self._lock:
            self._states[interview_id] = json.loads(json.dumps(state, ensure_ascii=False))

    def load_state(self, interview_id: str) -> dict[str, Any] | None:
        with self._lock:
            state = self._states.get(interview_id)
        return json.loads(json.dumps(state, ensure_ascii=False)) if state else None

    def delete_state(self, interview_id: str) -> None:
        with self._lock:
            self._states.pop(interview_id, None)

    def logs(self, interview_id: str) -> dict[str, Any] | None:
        with self._lock:
            logs = self._logs.get(interview_id)
        return json.loads(json.dumps(logs, ensure_ascii=False)) if logs else None

    def close(self) -> None:
        return None


def encode(value: Any) -> dict[str, Any]:
    """把 Python 值转成 Turso pipeline 的带类型 JSON。"""
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "real", "value": repr(value)}
    if isinstance(value, bytes):
        return {"type": "blob", "value": base64.b64encode(value).decode("ascii")}
    return {"type": "text", "value": str(value)}


def decode(cell: Any) -> Any:
    if not isinstance(cell, dict):
        return cell
    kind = cell.get("type")
    value = cell.get("value")
    if kind in (None, "null"):
        return None
    if kind == "integer":
        return int(value)
    if kind == "real":
        return float(value)
    return value


def statement(sql: str, args: Iterable[Any] = ()) -> dict[str, Any]:
    return {"sql": sql, "args": [encode(arg) for arg in args]}


INTERVIEW_UPSERT = """
insert into interviews (
    id, created_at, updated_at, role, industry, phase,
    total_questions, answered, overall_score, verdict, resume_chars, jd_chars
) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
on conflict(id) do update set
    updated_at = excluded.updated_at,
    role = excluded.role,
    industry = excluded.industry,
    phase = excluded.phase,
    total_questions = excluded.total_questions,
    answered = excluded.answered,
    overall_score = excluded.overall_score,
    verdict = excluded.verdict,
    resume_chars = excluded.resume_chars,
    jd_chars = excluded.jd_chars
"""

ANSWER_UPSERT = """
insert into answers (interview_id, turn_index, agent, question, answer, score, is_followup)
values (?, ?, ?, ?, ?, ?, ?)
on conflict(interview_id, turn_index) do update set
    agent = excluded.agent,
    question = excluded.question,
    answer = excluded.answer,
    score = excluded.score,
    is_followup = excluded.is_followup
"""

STATE_UPSERT = """
insert into session_states (interview_id, state, updated_at)
values (?, ?, ?)
on conflict(interview_id) do update set
    state = excluded.state,
    updated_at = excluded.updated_at
"""

LOG_UPSERT = """
insert into session_logs (interview_id, updated_at, summary, events)
values (?, ?, ?, ?)
on conflict(interview_id) do update set
    updated_at = excluded.updated_at,
    summary = excluded.summary,
    events = excluded.events
"""


def interview_statement(record: InterviewRecord) -> dict[str, Any]:
    return statement(INTERVIEW_UPSERT, (
        record.id, record.created_at, record.updated_at, record.role,
        record.industry, record.phase, record.total_questions,
        record.answered, record.overall_score, record.verdict,
        record.resume_chars, record.jd_chars,
    ))


def answer_statement(record: AnswerRecord) -> dict[str, Any]:
    return statement(ANSWER_UPSERT, (
        record.interview_id, record.index, record.agent,
        record.question, record.answer, record.score, record.is_followup,
    ))


def state_statement(interview_id: str, state: dict[str, Any]) -> dict[str, Any]:
    return statement(STATE_UPSERT, (
        interview_id,
        json.dumps(state, ensure_ascii=False),
        now(),
    ))


def logs_statement(interview_id: str, logs: dict[str, Any]) -> dict[str, Any]:
    return statement(LOG_UPSERT, (
        interview_id,
        now(),
        json.dumps(logs.get("summary") or {}, ensure_ascii=False),
        json.dumps(logs.get("events") or [], ensure_ascii=False),
    ))


@dataclass
class TursoStore:
    """通过 HTTP pipeline 访问 Turso；首次写入时自动建表。"""

    url: str
    token: str
    timeout: float = 10.0
    retries: int = 2
    backoff: float = 0.2
    name: str = "turso"
    _ready: bool = field(default=False, init=False, repr=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)
    _session: Any = field(default=None, init=False, repr=False)
    _session_lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def endpoint(self) -> str:
        base = self.url.strip().rstrip("/")
        if base.startswith("libsql://"):
            base = "https://" + base.removeprefix("libsql://")
        if base.endswith("/v2/pipeline"):
            return base
        return base + "/v2/pipeline"

    def session(self):
        """复用同一个 ``requests.Session``，避免每次调用都重新握手 TLS。"""
        with self._session_lock:
            if self._session is None:
                import requests

                self._session = requests.Session()
            return self._session

    def execute(
        self, statements: list[dict[str, Any]], *, retry: bool = True
    ) -> list[dict[str, Any]]:
        import requests

        payload = {
            "requests": [{"type": "execute", "stmt": stmt} for stmt in statements]
            + [{"type": "close"}]
        }
        attempts = self.retries + 1 if retry else 1
        response = None
        for attempt in range(attempts):
            if attempt:
                time.sleep(self.backoff * attempt)
            try:
                response = self.session().post(
                    self.endpoint(),
                    data=json.dumps(payload),
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Content-Type": "application/json",
                    },
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                if attempt + 1 < attempts:
                    continue
                raise StoreError("无法连接 Turso，请检查网络或实例是否休眠。") from exc
            if response.status_code in RETRY_STATUS and attempt + 1 < attempts:
                continue
            break
        if response is None:  # 兜底：循环未产生响应也没有抛错
            raise StoreError("无法连接 Turso，请检查网络或实例是否休眠。")
        if response.status_code >= 400:
            raise StoreError(f"Turso 返回 HTTP {response.status_code}。")
        try:
            body = response.json()
        except ValueError as exc:
            raise StoreError("Turso 返回了无法解析的响应。") from exc
        results = body.get("results") or []
        for item in results:
            if item.get("type") == "error":
                message = (item.get("error") or {}).get("message") or "未知错误"
                raise StoreError(f"Turso 执行失败：{message}")
        return [
            (item.get("response") or {}).get("result") or {}
            for item in results
            if item.get("type") == "ok" and (item.get("response") or {}).get("type") == "execute"
        ]

    def read(self, statements: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """只读查询：带有限重试，且不触发建表。

        表还没建（空库）时按「没有数据」返回空列表，让只读账号/只读实例也能查看历史；
        真正的网络或鉴权错误仍向上抛 ``StoreError``。
        """
        try:
            return self.execute(statements, retry=True)
        except StoreError as exc:
            if MISSING_TABLE_HINT in str(exc).lower():
                return []
            raise

    def ensure(self) -> None:
        if self._ready:
            return
        with self._lock:
            if self._ready:
                return
            self.execute([statement(sql) for sql in SCHEMA], retry=True)
            self._ready = True

    def save_interview(self, record: InterviewRecord) -> None:
        self.ensure()
        self.execute([interview_statement(record)])

    def save_answer(self, record: AnswerRecord) -> None:
        self.ensure()
        self.execute([answer_statement(record)])

    def save_bundle(
        self,
        interview: InterviewRecord,
        answers: list[AnswerRecord],
        state: dict[str, Any],
        logs: dict[str, Any] | None = None,
    ) -> None:
        """摘要、本轮新增答案与会话状态合并进一个 pipeline，只发一次 HTTP 请求。

        整批包在 ``begin`` / ``commit`` 里，失败时不会留下「摘要已更新、答案只写一半」。
        ``logs`` 给定时，调用日志也并入同一事务一起落库。
        """
        self.ensure()
        statements = [statement("begin"), interview_statement(interview)]
        statements.extend(answer_statement(record) for record in answers)
        statements.append(state_statement(interview.id, state))
        if logs is not None:
            statements.append(logs_statement(interview.id, logs))
        statements.append(statement("commit"))
        self.execute(statements)

    def history(
        self,
        limit: int = 20,
        offset: int = 0,
        *,
        industry: str | None = None,
        phase: str | None = None,
    ) -> list[dict[str, Any]]:
        where, args = where_clause(industry, phase)
        sql = (
            f"select {', '.join(HISTORY_COLUMNS)} from interviews{where} "
            "order by created_at desc, id desc limit ? offset ?"
        )
        results = self.read([statement(sql, (*args, limit, offset))])
        if not results:
            return []
        rows = results[0].get("rows") or []
        return [
            {name: decode(cell) for name, cell in zip(HISTORY_COLUMNS, row, strict=False)}
            for row in rows
        ]

    def count(self, *, industry: str | None = None, phase: str | None = None) -> int:
        where, args = where_clause(industry, phase)
        results = self.read([
            statement(f"select count(*) from interviews{where}", args),
        ])
        rows = results[0].get("rows") or [] if results else []
        return int(decode(rows[0][0]) or 0) if rows else 0

    def stats(self, days: int = 7) -> dict[str, Any]:
        start = day_window(days)[0]
        results = self.read([
            statement("select count(*), avg(overall_score) from interviews"),
            statement("select phase, count(*) from interviews group by phase"),
            statement(
                "select substr(created_at, 1, 10) as day, count(*) from interviews "
                "where substr(created_at, 1, 10) >= ? group by day",
                (start,),
            ),
        ])
        if len(results) < 3:
            return stats_payload(0, [], {}, {}, days)
        totals, phases, daily = results
        total_rows = totals.get("rows") or []
        total = int(decode(total_rows[0][0]) or 0) if total_rows else 0
        average = decode(total_rows[0][1]) if total_rows else None
        phase_counts = {
            str(decode(row[0]) or ""): int(decode(row[1]) or 0)
            for row in phases.get("rows") or []
        }
        daily_counts = {
            str(decode(row[0])): int(decode(row[1]) or 0)
            for row in daily.get("rows") or []
        }
        scores = [average] if average is not None else []
        return stats_payload(total, scores, phase_counts, daily_counts, days)

    def find(self, interview_id: str) -> dict[str, Any] | None:
        sql = (
            f"select {', '.join(HISTORY_COLUMNS)} from interviews "
            "where id = ? limit 1"
        )
        results = self.read([statement(sql, (interview_id,))])
        rows = results[0].get("rows") or [] if results else []
        if not rows:
            return None
        return {
            name: decode(cell)
            for name, cell in zip(HISTORY_COLUMNS, rows[0], strict=False)
        }

    def answers(self, interview_id: str) -> list[dict[str, Any]]:
        sql = (
            f"select {', '.join(ANSWER_COLUMNS)} from answers "
            "where interview_id = ? order by turn_index asc"
        )
        results = self.read([statement(sql, (interview_id,))])
        if not results:
            return []
        rows = results[0].get("rows") or []
        items = [
            {name: decode(cell) for name, cell in zip(ANSWER_COLUMNS, row, strict=False)}
            for row in rows
        ]
        for item in items:
            item["index"] = item.pop("turn_index")
            item["is_followup"] = bool(item["is_followup"])
        return items

    def delete(self, interview_id: str) -> bool:
        """一个 pipeline 内清空摘要、答案与会话状态；返回记录此前是否存在。"""
        self.ensure()
        results = self.execute([
            statement("begin"),
            statement("select count(*) from interviews where id = ?", (interview_id,)),
            statement("delete from answers where interview_id = ?", (interview_id,)),
            statement("delete from session_states where interview_id = ?", (interview_id,)),
            statement("delete from session_logs where interview_id = ?", (interview_id,)),
            statement("delete from interviews where id = ?", (interview_id,)),
            statement("commit"),
        ])
        rows = results[1].get("rows") or []
        return bool(int(decode(rows[0][0]) or 0)) if rows else False

    def save_state(self, interview_id: str, state: dict[str, Any]) -> None:
        self.ensure()
        self.execute([state_statement(interview_id, state)])

    def load_state(self, interview_id: str) -> dict[str, Any] | None:
        results = self.read([
            statement(
                "select state from session_states where interview_id = ? limit 1",
                (interview_id,),
            ),
        ])
        rows = results[0].get("rows") or [] if results else []
        if not rows:
            return None
        raw = decode(rows[0][0])
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise StoreError("会话状态损坏，无法恢复。") from exc

    def delete_state(self, interview_id: str) -> None:
        self.ensure()
        self.execute([
            statement("delete from session_states where interview_id = ?", (interview_id,)),
        ])

    def logs(self, interview_id: str) -> dict[str, Any] | None:
        results = self.read([
            statement(
                "select summary, events from session_logs where interview_id = ? limit 1",
                (interview_id,),
            ),
        ])
        rows = results[0].get("rows") or [] if results else []
        if not rows:
            return None
        summary = decode(rows[0][0])
        events = decode(rows[0][1])
        return {
            "summary": json.loads(summary) if summary else {},
            "events": json.loads(events) if events else [],
        }

    def close(self) -> None:
        with self._session_lock:
            session, self._session = self._session, None
        if session is not None:
            session.close()


def build_store(config: StoreConfig | None = None) -> Store:
    """有 TURSO_DATABASE_URL 与 TURSO_AUTH_TOKEN 就落库，否则降级为无持久化。

    只配置了一半时明确告警，避免把「写错配置」误判成「本来就没配」。
    """
    config = config or load_store_config()
    if not config.configured:
        if config.url or config.token:
            logger.log(logging.WARNING,
                "Turso 配置不完整：需要同时提供 TURSO_DATABASE_URL 与 "
                "TURSO_AUTH_TOKEN，已退回无持久化模式。"
            )
        return NullStore()
    return TursoStore(config.url, getattr(config, 'token'))
