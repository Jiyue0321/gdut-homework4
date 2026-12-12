"""面试会话落库的公共实现，供 FastAPI 与 Streamlit 两套入口共用。

持久化是增强项：任何写入失败都只记日志，不能打断面试主流程。
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from agent.store import AnswerRecord, InterviewRecord, Store

logger = logging.getLogger(__name__)

STORAGE_WARNING = "面试记录暂时无法保存，请稍后重试。"


def persist_session(
    repo: Store,
    interview_id: str,
    session: Any,
    *,
    created_at: str,
    revision: int = 0,
    persisted_turns: int = 0,
    logs: dict[str, Any] | None = None,
    on_error: Callable[[str], None] | None = None,
) -> int:
    """把一次面试的会话概要与新增轮次 upsert 到存储层。

    只写入 ``persisted_turns`` 之后的新答案，避免每答一题就重写全部历史轮次；
    摘要、答案与会话状态合并成一次 ``save_bundle`` 调用（Turso 端是单个 pipeline）。

    返回已确认写入的轮次数：成功时是当前总轮次，失败时退回 ``persisted_turns``，
    调用方据此决定下次从哪一轮继续写。
    """
    if session is None:
        return persisted_turns
    report = session.report_data or {}
    total = len(session.turns)
    start = max(0, min(persisted_turns, total))
    answers = [
        AnswerRecord(
            interview_id=interview_id,
            index=index,
            agent=turn.agent,
            question=turn.question,
            answer=turn.answer,
            score=turn.score.overall,
            is_followup=turn.is_followup,
        )
        for index, turn in enumerate(session.turns[start:], start=start)
    ]
    try:
        repo.save_bundle(
            InterviewRecord(
                id=interview_id,
                role=session.role_title,
                industry=session.industry,
                phase=session.phase.value,
                total_questions=len(session.plan.slots) if session.plan else 0,
                answered=total,
                overall_score=report.get("overall_score"),
                verdict=str(report.get("verdict") or ""),
                resume_chars=len(session.resume_text),
                jd_chars=len(session.jd_text),
                created_at=created_at,
            ),
            answers,
            {
                "revision": revision,
                "created_at": created_at,
                "session": session.to_state(),
            },
            logs,
        )
    except Exception:  # noqa: BLE001 - 存储是增强项，不能影响正常面试
        logger.warning("面试记录写入失败，已跳过：%s", interview_id, exc_info=True)
        if on_error is not None:
            on_error(STORAGE_WARNING)
        return persisted_turns
    return total
