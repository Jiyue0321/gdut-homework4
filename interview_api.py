"""Vue 前端使用的本地 HTTP API，面试会话只保存在当前 Python 进程。"""

from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict, dataclass, field
import hmac
import logging
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Annotated, Callable, Iterator, Literal
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import UUID4, BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from agent import intent, prompts
from agent.asr_xfyun import ASRError
from agent.asr_xfyun import MAX_AUDIO_BYTES as ASR_MAX_BYTES
from agent.asr_xfyun import MAX_SECONDS as ASR_MAX_SECONDS
from agent.config import (
    PROVIDERS,
    load_access_config,
    load_config,
    load_rate_limit_config,
    load_voice_config,
)
from agent.llm import (
    DEFAULT_FREQUENCY_PENALTY,
    DEFAULT_MAX_TOKENS,
    DEFAULT_PRESENCE_PENALTY,
    DEFAULT_TEMPERATURE,
    LLMClient,
)
from agent.orchestrator import InterviewConfig, InterviewSession, Orchestrator
from agent.persistence import persist_session
from agent.ratelimit import TokenBucketLimiter
from agent.state import AGENT_LABELS, Phase
from agent.store import Store, StoreError, build_store, now as store_now
from agent.telemetry import CountingChat, InstrumentedTools, Recorder
from agent.tools import ToolProvider, open_tools
from agent.voice import build_asr
from mcp_server import toolkit
from mcp_server.document import MAX_BYTES, DocumentError
from mcp_server.interview_server import mcp
from mcp_server.question_bank import INDUSTRY_KEYWORDS, industries_in_bank, load_bank

DIST = Path(__file__).resolve().parent / "frontend" / "dist"
SESSION_TTL = 60 * 60
MAX_SESSIONS = 64
# 单次请求体总大小上限：略高于单个文本字段上限，足以容纳一次正常提交，
# 但挡住「两个 10 MB 字段拼在一起」这类把进程内存吃满的请求。
MAX_REQUEST_BYTES = 12 * 1024 * 1024
# 调用大模型/语音识别的接口更贵，限流时按更高权重扣令牌。
RATE_LIMIT_COSTS = {
    "/api/asr": 2.0,
    "/api/documents/extract": 2.0,
}
# 只读的公开元数据不占用限流配额，避免前台一进页面就被自己限流。
RATE_LIMIT_EXEMPT = {"/api/questions"}
logger = logging.getLogger(__name__)
SourceText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_BYTES)]
PROMPT_NAMES = (
    "RESUME_ANALYST", "JD_ANALYST", "INTERVIEWER_CONTEXT", "INTERVIEWER_SCORE_RULES",
    "INTERVIEWER_QUESTION_RULES", "CROSS_EXAM", "EVALUATOR", "REPORT_WRITER",
)
# 题库是前台渲染选项所需的公开元数据；其余 /api 在配置口令后都需要凭证。
PUBLIC_API_PATHS = {"/api/questions"}


def access_token_from(request: Request) -> str:
    """优先读 X-API-Token，其次兼容标准的 Authorization: Bearer。"""
    direct = request.headers.get("x-api-token", "").strip()
    if direct:
        return direct
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


def access_allowed(request: Request) -> bool:
    """未配置 API_ACCESS_TOKEN 时保持开放；配置后要求请求头里的口令一致。"""
    access = load_access_config()
    if not access.enabled:
        return True
    return hmac.compare_digest(
        access_token_from(request).encode("utf-8"), access.token.encode("utf-8")
    )


class StartBody(BaseModel):
    resume: SourceText
    jd: SourceText
    role: str = Field(default="", max_length=100)
    industry: str = Field(default="自动", max_length=30)


class RevisionBody(BaseModel):
    revision: int = Field(ge=0)


class AnswerBody(RevisionBody):
    answer: str = Field(max_length=MAX_BYTES)


@dataclass
class Entry:
    lock: Lock = field(default_factory=Lock)
    touched: float = field(default_factory=monotonic)
    created_at: str = field(default_factory=store_now)
    recorder: Recorder = field(default_factory=Recorder)
    session: InterviewSession | None = None
    orchestrator: Orchestrator | None = None
    client: LLMClient | None = None
    tools: ToolProvider | None = None
    revision: int = 0
    persisted_turns: int = 0
    storage_warning: str = ""

    def close(self) -> None:
        if self.orchestrator is not None:
            self.orchestrator.close()
        if self.client is not None:
            self.client.close()


class Interviews:
    def __init__(self) -> None:
        self.entries: dict[UUID, Entry] = {}
        self.lock = Lock()

    @contextmanager
    def use(
        self, key: UUID, *, create: bool = False, restore: Callable[[], Entry | None] | None = None
    ) -> Iterator[Entry]:
        with self.lock:
            entry = self.entries.get(key)
            if entry is None:
                # 内存未命中且允许恢复时，从持久化层重建会话（进程重启/多 worker 场景）。
                entry = restore() if restore is not None and not create else None
                if entry is None:
                    if not create:
                        raise HTTPException(404, "面试会话已结束或过期，请重新开始。")
                    if not self._reserve():
                        raise HTTPException(503, "当前会话数已达上限，请稍后再试。")
                    entry = Entry()
                elif not self._reserve():
                    entry.close()
                    raise HTTPException(503, "当前会话数已达上限，请稍后再试。")
                self.entries[key] = entry
            if not entry.lock.acquire(blocking=False):
                raise HTTPException(409, "当前面试仍在处理上一请求，请稍候。")
        try:
            yield entry
        finally:
            entry.touched = monotonic()
            entry.lock.release()

    def _reserve(self) -> bool:
        """为即将加入的会话腾出一个位置；调用方已持有 ``self.lock``。

        先清掉超时未用的会话，再按 ``touched`` 从旧到新淘汰空闲会话（LRU）。
        正在处理请求（持锁）的会话不会被淘汰；腾不出位置时返回 ``False``。
        """
        now = monotonic()
        expired = [
            identifier for identifier, entry in self.entries.items()
            if not entry.lock.locked() and now - entry.touched >= SESSION_TTL
        ]
        for identifier in expired:
            self.entries.pop(identifier).close()

        while len(self.entries) >= MAX_SESSIONS:
            idle = [
                (entry.touched, identifier)
                for identifier, entry in self.entries.items()
                if not entry.lock.locked()
            ]
            if not idle:
                return False
            _, identifier = min(idle)
            self.entries.pop(identifier).close()
        return True

    def remove(self, key: UUID) -> None:
        # 调用方已持有该会话的锁。
        with self.lock:
            entry = self.entries.pop(key)
        entry.close()

    def discard(self, key: UUID) -> None:
        """删除历史记录时顺带断开内存中的同 ID 会话（不存在则忽略）。"""
        with self.lock:
            entry = self.entries.pop(key, None)
        if entry is not None:
            entry.close()

    def close(self) -> None:
        with self.lock:
            for entry in self.entries.values():
                entry.close()
            self.entries.clear()


def current_session(entry: Entry) -> InterviewSession:
    if entry.session is None:
        raise HTTPException(404, "面试尚未开始，请回到录入页。")
    return entry.session


def check_revision(entry: Entry, revision: int) -> None:
    if entry.revision != revision:
        raise HTTPException(409, "面试进度已更新，请刷新会话后继续。")


def public_error(message: str) -> str:
    if not message:
        return ""
    if message.startswith("大模型鉴权失败"):
        return "大模型鉴权失败，请检查服务端的 API Key 和账户额度。"
    if message.startswith("大模型响应超时"):
        return "大模型响应超时，请稍后重试。"
    if "没有拿到题目" in message or message == "面试官没有给出问题，请重试":
        return "面试官暂时没有给出下一题，请重试。"
    return "面试处理失败，请稍后重试。"


def snapshot(entry: Entry) -> dict:
    session = current_session(entry)
    report = None
    if session.finished:
        report = {name: value for name, value in session.report_data.items() if name != "turns"}
    partial = toolkit.aggregate_scores(session.turn_records(), session.weights()) if session.turns else {}
    return {
        "phase": session.phase.value,
        "revision": entry.revision,
        "role": session.role_title,
        "industry": session.industry,
        "question_index": session.slot_index,
        "total_questions": len(session.plan.slots) if session.plan else 0,
        "current_agent": session.current_agent,
        "question": session.current_question.model_dump() if session.current_question else None,
        "is_followup": session.followup_used,
        "radar": session.radar,
        "gaps": session.gaps,
        "profile": session.profile.model_dump() if session.profile else None,
        "turns": [
            {**turn.model_dump(), "competency": pair["competency"]}
            for turn, pair in zip(session.turns, session.qa_pairs, strict=True)
        ],
        "partial_score": partial.get("overall_score"),
        "report": report,
        "has_narrative": bool(session.narrative),
        "error": public_error(session.error),
        "storage_warning": entry.storage_warning,
        "metrics": entry.recorder.summary(),
        "logs": [
            {**event, "message": event["message"].split(" -> ", 1)[0]}
            if event["kind"] == "tool" else dict(event)
            for event in entry.recorder.events
        ],
    }


def persist(repo: Store, interview_id: UUID, entry: Entry) -> None:
    """把当前会话写入持久化层。失败只记日志，绝不打断面试主流程。"""
    warning = {"message": ""}

    def remember_warning(message: str) -> None:
        warning["message"] = message

    entry.persisted_turns = persist_session(
        repo, str(interview_id), entry.session,
        created_at=entry.created_at, revision=entry.revision,
        persisted_turns=entry.persisted_turns,
        logs=entry.recorder.to_log(),
        on_error=remember_warning,
    )
    # 本次写入成功则清空告警，失败则暴露给前端（不中断面试）。
    entry.storage_warning = warning["message"]


def restore_entry(repo: Store, interview_id: UUID) -> Entry | None:
    """从持久化层重建会话与编排器；内存未命中时调用。

    状态损坏、配置缺失或工具装配失败都视为无法恢复，返回 None 由调用方返回 404。
    """
    try:
        state = repo.load_state(str(interview_id))
    except StoreError as exc:
        logger.warning("读取会话状态失败：%s", interview_id, exc_info=True)
        return None
    if not state or not state.get("session"):
        return None
    try:
        session = InterviewSession.from_state(state["session"])
        config = load_config()
        recorder = Recorder()
        try:
            recorder.load_log(repo.logs(str(interview_id)))
        except StoreError:
            logger.warning("读取调用日志失败：%s", interview_id, exc_info=True)
        client = LLMClient(config)
        tools = InstrumentedTools(open_tools(config), recorder)
        orchestrator = Orchestrator(
            CountingChat(client, recorder), tools,
            InterviewConfig(industry=session.industry),
        )
        return Entry(
            created_at=state.get("created_at") or store_now(),
            recorder=recorder,
            session=session,
            orchestrator=orchestrator,
            client=client,
            tools=tools,
            revision=int(state.get("revision") or 0),
            persisted_turns=len(session.turns),
        )
    except Exception:  # noqa: BLE001 - 恢复失败按「会话不存在」处理
        logger.warning("恢复会话失败：%s", interview_id, exc_info=True)
        return None


def create_app(
    *, serve_frontend: bool = True, streamlit_cloud: bool = False, store: Store | None = None,
) -> FastAPI:
    interviews = Interviews()
    repo = store or build_store()
    rate_limit = load_rate_limit_config()
    limiter = TokenBucketLimiter(rate_limit.per_minute, rate_limit.burst)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        interviews.close()
        repo.close()

    application = FastAPI(title="面面俱到 API", lifespan=lifespan)

    @application.exception_handler(RequestValidationError)
    async def invalid_input(_request: Request, _error: RequestValidationError):
        return JSONResponse({"detail": "请求参数无效，请检查输入内容及长度。"}, status_code=422)

    @application.middleware("http")
    async def require_api_access(request: Request, call_next):
        route_path = request.url.path.removeprefix(request.scope.get("root_path", ""))
        if (
            route_path.startswith("/api/")
            and route_path not in PUBLIC_API_PATHS
            and not access_allowed(request)
        ):
            return JSONResponse(
                {"detail": "需要访问凭证：请在请求头提供 X-API-Token 或 Authorization: Bearer。"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)

    @application.middleware("http")
    async def limit_api_requests(request: Request, call_next):
        route_path = request.url.path.removeprefix(request.scope.get("root_path", ""))
        if route_path.startswith("/api/") and route_path not in RATE_LIMIT_EXEMPT:
            key = request.client.host if request.client else "unknown"
            wait = limiter.consume(key, RATE_LIMIT_COSTS.get(route_path, 1.0))
            if wait > 0:
                return JSONResponse(
                    {"detail": "请求过于频繁，请稍后再试。"},
                    status_code=429,
                    headers={"Retry-After": str(limiter.retry_after(wait))},
                )
        return await call_next(request)

    @application.middleware("http")
    async def enforce_request_size(request: Request, call_next):
        route_path = request.url.path.removeprefix(request.scope.get("root_path", ""))
        if route_path.startswith("/api/") and request.method in {"POST", "PUT", "PATCH"}:
            raw_length = request.headers.get("content-length", "").strip()
            if raw_length.isdigit() and int(raw_length) > MAX_REQUEST_BYTES:
                return JSONResponse(
                    {"detail": "请求体过大，请缩小简历、JD 或文件后重试。"},
                    status_code=413,
                )
        return await call_next(request)

    @application.middleware("http")
    async def prevent_api_cache(request: Request, call_next):
        response = await call_next(request)
        route_path = request.url.path.removeprefix(request.scope.get("root_path", ""))
        if route_path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            if streamlit_cloud and response.status_code in {415, 422}:
                # Community Cloud replaces these client errors with a generic 500.
                # Keep the JSON detail and use Bad Request on the hosted mount.
                response.status_code = 400
        return response

    @application.get("/api/config")
    async def settings():
        config = load_config()
        voice = load_voice_config()
        endpoint = urlsplit(config.base_url) if config.base_url else None
        base_url = (
            urlunsplit((endpoint.scheme, endpoint.netloc.rsplit("@", 1)[-1], endpoint.path, "", ""))
            if endpoint is not None else ""
        )
        if config.api_key:
            base_url = base_url.replace(config.api_key, "•••")
        provider = next((name for name, preset in PROVIDERS.items() if preset["base_url"] == base_url), "自定义")
        return {
            "configured": config.configured,
            "provider": provider,
            "model": config.model.replace(config.api_key, "•••") if config.api_key else config.model,
            "base_url": base_url,
            "use_mcp": config.use_mcp,
            "voice": {
                "enabled": voice.available,
                "configured": voice.configured,
                "language": voice.language,
            },
            "storage": repo.name,
            "tool_count": len(await mcp.list_tools()),
            "temperature": DEFAULT_TEMPERATURE,
            "max_tokens": DEFAULT_MAX_TOKENS,
            "frequency_penalty": DEFAULT_FREQUENCY_PENALTY,
            "presence_penalty": DEFAULT_PRESENCE_PENALTY,
            "interview": asdict(InterviewConfig()),
            "agents": AGENT_LABELS,
        }

    @application.get("/api/admin/config")
    async def admin_settings():
        """Prompt 模板与行业关键词属于内部资产，单独放在受保护的后台接口。"""
        return {
            "prompts": {name: getattr(prompts, name) for name in PROMPT_NAMES},
            "industry_keywords": INDUSTRY_KEYWORDS,
        }

    @application.get("/api/questions")
    def questions():
        return {"questions": load_bank(), "industries": industries_in_bank()}

    @application.get("/api/history")
    def history(
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
        industry: Annotated[str | None, Query(min_length=1, max_length=30)] = None,
        phase: Annotated[str | None, Query(min_length=1, max_length=30)] = None,
    ):
        try:
            items = repo.history(limit, offset, industry=industry, phase=phase)
            total = repo.count(industry=industry, phase=phase)
        except StoreError as exc:
            raise HTTPException(503, "历史记录暂时不可用，请检查存储配置后重试。") from exc
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "storage": repo.name,
        }

    @application.get("/api/stats")
    def stats(days: Annotated[int, Query(ge=1, le=90)] = 7):
        try:
            return repo.stats(days)
        except StoreError as exc:
            raise HTTPException(503, "统计数据暂时不可用，请检查存储配置后重试。") from exc

    @application.get("/api/history/{interview_id}")
    def history_detail(interview_id: UUID4):
        try:
            item = repo.find(str(interview_id))
            answers = repo.answers(str(interview_id)) if item is not None else []
            logs = repo.logs(str(interview_id)) if item is not None else None
        except StoreError as exc:
            raise HTTPException(503, "历史记录暂时不可用，请检查存储配置后重试。") from exc
        if item is None:
            raise HTTPException(404, "未找到该面试记录。")
        logs = logs or {}
        return {
            "item": item,
            "answers": answers,
            "storage": repo.name,
            "metrics": logs.get("summary") or None,
            "logs": logs.get("events") or [],
        }

    @application.get("/api/history/{interview_id}/report/{format}")
    def history_report(interview_id: UUID4, format: Literal["md", "pdf"]):
        """从持久化的会话状态导出报告，不依赖内存会话或大模型配置。"""
        try:
            item = repo.find(str(interview_id))
            state = repo.load_state(str(interview_id)) if item is not None else None
        except StoreError as exc:
            raise HTTPException(503, "历史记录暂时不可用，请检查存储配置后重试。") from exc
        if item is None:
            raise HTTPException(404, "未找到该面试记录。")
        report = ((state or {}).get("session") or {}).get("report_data") or {}
        if not report:
            raise HTTPException(409, "该记录没有可导出的复盘报告。")
        try:
            if format == "pdf":
                content = toolkit.render_report_pdf_bytes(report)
                media_type = "application/pdf"
            else:
                content = toolkit.render_report_md(report).encode("utf-8")
                media_type = "text/markdown"
        except Exception as exc:
            raise HTTPException(502, "报告导出失败，请稍后重试。") from exc
        filename = quote(f"面试复盘报告.{format}")
        return Response(content, media_type=media_type, headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
        })

    @application.delete("/api/history/{interview_id}", status_code=204)
    def delete_history(interview_id: UUID4):
        try:
            deleted = repo.delete(str(interview_id))
        except StoreError as exc:
            raise HTTPException(503, "历史记录暂时不可用，请检查存储配置后重试。") from exc
        if not deleted:
            raise HTTPException(404, "未找到该面试记录。")
        # 若该会话仍在内存中，一并断开，避免删除后还能继续作答。
        interviews.discard(interview_id)
        return Response(status_code=204)

    @application.post("/api/asr")
    async def transcribe(request: Request):
        voice = load_voice_config()
        if not voice.available:
            raise HTTPException(503, "语音输入未启用，请在服务端配置讯飞语音听写凭证。")
        if request.headers.get("content-type", "").split(";", 1)[0] != "application/octet-stream":
            raise HTTPException(415, "请以文件二进制上传录音。")
        buffer = bytearray()
        async for chunk in request.stream():
            if len(buffer) + len(chunk) > ASR_MAX_BYTES:
                raise HTTPException(413, f"录音不能超过 {ASR_MAX_SECONDS} 秒。")
            buffer.extend(chunk)
        try:
            text = await run_in_threadpool(build_asr(voice).transcribe, bytes(buffer))
        except ASRError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"text": text}

    @application.post("/api/documents/extract")
    async def extract_document(
        request: Request,
        filename: Annotated[str, Query(min_length=1, max_length=255)],
    ):
        if request.headers.get("content-type", "").split(";", 1)[0] != "application/octet-stream":
            raise HTTPException(415, "请以文件二进制上传。")
        buffer = bytearray()
        async for chunk in request.stream():
            if len(buffer) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "文件不能超过 10 MB。")
            buffer.extend(chunk)
        try:
            return await run_in_threadpool(toolkit.extract_document_text, filename, bytes(buffer))
        except DocumentError as exc:
            raise HTTPException(422, str(exc)) from exc

    @application.put("/api/interviews/{interview_id}")
    def start(interview_id: UUID4, body: StartBody):
        with interviews.use(interview_id, create=True) as entry:
            if entry.session is not None:
                return snapshot(entry)
            try:
                if body.industry not in {"自动", "通用", *industries_in_bank()}:
                    raise HTTPException(422, "请选择题库中的目标行业。")
                config = load_config()
                if not config.configured:
                    raise HTTPException(503, "请在项目根目录的 .env 填写 OPENAI_API_KEY，再重启 Python 服务。")
                entry.client = LLMClient(config)
                entry.tools = InstrumentedTools(open_tools(config), entry.recorder)
                entry.orchestrator = Orchestrator(
                    CountingChat(entry.client, entry.recorder),
                    entry.tools,
                    InterviewConfig(industry=body.industry),
                )
                entry.session = entry.orchestrator.start(body.resume, body.jd, body.role)
                if entry.session.phase == Phase.IDLE:
                    raise HTTPException(502, public_error(entry.session.error))
            except HTTPException:
                interviews.remove(interview_id)
                raise
            except Exception as exc:
                interviews.remove(interview_id)
                raise HTTPException(502, "无法启动面试，请检查模型与工具配置。") from exc
            persist(repo, interview_id, entry)
            return snapshot(entry)

    @application.get("/api/interviews/{interview_id}")
    def get_interview(interview_id: UUID4):
        with interviews.use(
            interview_id, restore=lambda: restore_entry(repo, interview_id)
        ) as entry:
            return snapshot(entry)

    @application.post("/api/interviews/{interview_id}/answers")
    def answer(interview_id: UUID4, body: AnswerBody):
        with interviews.use(
            interview_id, restore=lambda: restore_entry(repo, interview_id)
        ) as entry:
            session = current_session(entry)
            check_revision(entry, body.revision)
            if session.phase != Phase.INTERVIEW or session.current_question is None:
                raise HTTPException(409, "当前没有待回答的问题，请查看面试进度。")
            verdict = intent.check_answer(body.answer, min_chars=intent.MIN_ANSWER_CHARS)
            if not verdict.valid:
                raise HTTPException(422, verdict.message)
            assert entry.orchestrator is not None
            entry.orchestrator.answer(session, body.answer)
            entry.revision += 1
            persist(repo, interview_id, entry)
            return snapshot(entry)

    @application.post("/api/interviews/{interview_id}/retry")
    def retry(interview_id: UUID4, body: RevisionBody):
        with interviews.use(
            interview_id, restore=lambda: restore_entry(repo, interview_id)
        ) as entry:
            session = current_session(entry)
            check_revision(entry, body.revision)
            if not session.error or session.current_question is not None:
                raise HTTPException(409, "该阶段无需重试，请继续当前操作。")
            assert entry.orchestrator is not None
            entry.orchestrator.retry(session)
            entry.revision += 1
            persist(repo, interview_id, entry)
            return snapshot(entry)

    @application.get("/api/interviews/{interview_id}/report/{format}")
    def download_report(interview_id: UUID4, format: Literal["md", "pdf"]):
        with interviews.use(
            interview_id, restore=lambda: restore_entry(repo, interview_id)
        ) as entry:
            session = current_session(entry)
            if not session.finished:
                raise HTTPException(409, "面试复盘尚未生成。")
            assert entry.tools is not None
            try:
                if format == "pdf":
                    content = entry.tools.render_report_pdf(session.report_data)
                    media_type = "application/pdf"
                else:
                    content = entry.tools.render_report_md(session.report_data).encode("utf-8")
                    media_type = "text/markdown"
            except Exception as exc:
                raise HTTPException(502, "报告导出失败，请稍后重试。") from exc
            filename = quote(f"面试复盘报告.{format}")
            return Response(content, media_type=media_type, headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            })

    @application.delete("/api/interviews/{interview_id}", status_code=204)
    def end_interview(interview_id: UUID4):
        with interviews.use(interview_id):
            interviews.remove(interview_id)
        try:
            repo.delete_state(str(interview_id))
        except StoreError as exc:
            logger.warning("删除会话状态失败：%s", interview_id, exc_info=True)
        return Response(status_code=204)

    if serve_frontend and (DIST / "index.html").is_file():
        application.mount("/", StaticFiles(directory=DIST, html=True), name="vue")
    return application


app = create_app()
