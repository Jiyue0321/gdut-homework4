"""面试会话落库的公共实现，供 FastAPI 与 Streamlit 两套入口共用。

持久化是增强项：任何写入失败都只记日志，不能打断面试主流程。
"""

from __future__ import annotations

import logging
from typing import Any

from agent.store import AnswerRecord, InterviewRecord, Store

logger = logging.getLogger(__name__)


def persist_session(
    repo: Store, interview_id: str, session: Any, *, created_at: str, revision: int = 0
) -> None:
    """把一次面试的会话概要与逐题记录 upsert 到存储层。

    同时保存一份可序列化的完整会话状态，供进程重启后恢复续答与报告导出。
    """
    if session is None:
        return
    report = session.report_data or {}
    try:
        repo.save_interview(InterviewRecord(
            id=interview_id,
            role=session.role_title,
            industry=session.industry,
            phase=session.phase.value,
            total_questions=len(session.plan.slots) if session.plan else 0,
            answered=len(session.turns),
            overall_score=report.get("overall_score"),
            verdict=str(report.get("verdict") or ""),
            resume_chars=len(session.resume_text),
            jd_chars=len(session.jd_text),
            created_at=created_at,
        ))
        for index, turn in enumerate(session.turns):
            repo.save_answer(AnswerRecord(
                interview_id=interview_id,
                index=index,
                agent=turn.agent,
                question=turn.question,
                answer=turn.answer,
                score=turn.score.overall,
                is_followup=turn.is_followup,
            ))
        repo.save_state(interview_id, {
            "revision": revision,
            "created_at": created_at,
            "session": session.to_state(),
        })
    except Exception:  # noqa: BLE001 - 存储是增强项，不能影响正常面试
        logger.warning("面试记录写入失败，已跳过：%s", interview_id, exc_info=True)
