"""面试编排器：确定性状态机，掌握阶段、题量、追问与评分聚合。

智能体的自主性限于「问什么、怎么追问」，流程边界由代码保证可复现、可测试。
"""

from __future__ import annotations

import atexit
import zlib
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence

from agent import intent
from agent.agents import evaluator, interviewers, jd, report, resume
from agent.mcp_client import ToolError
from agent.text import DUPLICATE_THRESHOLD, is_duplicate_question, question_similarity
from agent.state import (
    AGENT_LABELS,
    AgentName,
    AnswerScore,
    CompetencyModel,
    CrossExam,
    InterviewPlan,
    Phase,
    Question,
    ResumeProfile,
    Slot,
    Turn,
    TurnDecision,
)


@dataclass(frozen=True)
class InterviewConfig:
    max_questions: int = 6
    allow_followups: bool = True
    run_cross_exam: bool = True
    industry: str = "自动"
    bank_questions_per_slot: int = 2

    @property
    def agent_cycle(self) -> tuple[AgentName, ...]:
        return ("hr", "tech", "pressure")


@dataclass
class InterviewSession:
    """一次面试的全部状态，可序列化后放进 Streamlit session_state。"""

    phase: Phase = Phase.IDLE
    resume_text: str = ""
    jd_text: str = ""
    role_title: str = ""
    industry: str = "通用"
    profile: ResumeProfile | None = None
    competency_model: CompetencyModel | None = None
    radar: list[dict[str, Any]] = field(default_factory=list)
    gaps: list[dict[str, Any]] = field(default_factory=list)
    plan: InterviewPlan | None = None
    slot_index: int = 0
    current_question: Question | None = None
    current_agent: AgentName = "hr"
    turns: list[Turn] = field(default_factory=list)
    cross_exam: CrossExam | None = None
    report_data: dict[str, Any] = field(default_factory=dict)
    narrative: dict[str, Any] = field(default_factory=dict)
    followup_used: bool = False
    error: str = ""
    # 预取的下一题：用户在读题 / 打字期间后台生成，提交回答时直接取用，
    # 把出题耗时从「点击提交后」挪到「用户作答时」。不参与序列化快照。
    prefetched: tuple[int, Future] | None = field(default=None, repr=False, compare=False)

    @property
    def finished(self) -> bool:
        return self.phase in {Phase.REPORT, Phase.DONE}

    @property
    def qa_pairs(self) -> list[dict[str, Any]]:
        return [
            {
                "index": i,
                "agent": t.agent,
                "agent_label": AGENT_LABELS[t.agent],
                "question": t.question,
                "answer": t.answer,
                "overall": t.score.overall,
                "competency": self._competency_of(t),
                "comment": t.score.comment,
                "evidence": t.score.evidence,
                "is_followup": t.is_followup,
            }
            for i, t in enumerate(self.turns)
        ]

    def _competency_of(self, turn: Turn) -> str:
        if self.plan and 0 <= turn.slot_index < len(self.plan.slots):
            return self.plan.slots[turn.slot_index].competency
        return ""

    def turn_records(self) -> list[dict[str, Any]]:
        return [
            {
                "competency": self._competency_of(t),
                "score": t.score.overall,
                "dimensions": t.score.dimensions,
            }
            for t in self.turns
        ]

    def weights(self) -> dict[str, float]:
        if not self.competency_model:
            return {}
        return {c.name: c.weight for c in self.competency_model.competencies}

    def to_state(self) -> dict[str, Any]:
        """导出可序列化的会话状态：用于落库后在进程重启时恢复。

        ``prefetched`` 是线程池 Future，属于运行时字段，不参与序列化。
        """
        return {
            "phase": self.phase.value,
            "resume_text": self.resume_text,
            "jd_text": self.jd_text,
            "role_title": self.role_title,
            "industry": self.industry,
            "profile": self.profile.model_dump() if self.profile else None,
            "competency_model": (
                self.competency_model.model_dump() if self.competency_model else None
            ),
            "radar": self.radar,
            "gaps": self.gaps,
            "plan": self.plan.model_dump() if self.plan else None,
            "slot_index": self.slot_index,
            "current_question": (
                self.current_question.model_dump() if self.current_question else None
            ),
            "current_agent": self.current_agent,
            "turns": [turn.model_dump() for turn in self.turns],
            "cross_exam": self.cross_exam.model_dump() if self.cross_exam else None,
            "report_data": self.report_data,
            "narrative": self.narrative,
            "followup_used": self.followup_used,
            "error": self.error,
        }

    @classmethod
    def from_state(cls, data: Mapping[str, Any]) -> "InterviewSession":
        """从 ``to_state()`` 的结果重建会话；缺字段走默认值，容错旧数据。"""
        return cls(
            phase=Phase(data.get("phase", Phase.IDLE.value)),
            resume_text=data.get("resume_text", ""),
            jd_text=data.get("jd_text", ""),
            role_title=data.get("role_title", ""),
            industry=data.get("industry", "通用"),
            profile=(
                ResumeProfile.model_validate(data["profile"])
                if data.get("profile") else None
            ),
            competency_model=(
                CompetencyModel.model_validate(data["competency_model"])
                if data.get("competency_model") else None
            ),
            radar=list(data.get("radar") or []),
            gaps=list(data.get("gaps") or []),
            plan=(
                InterviewPlan.model_validate(data["plan"])
                if data.get("plan") else None
            ),
            slot_index=int(data.get("slot_index", 0)),
            current_question=(
                Question.model_validate(data["current_question"])
                if data.get("current_question") else None
            ),
            current_agent=data.get("current_agent", "hr"),
            turns=[Turn.model_validate(turn) for turn in data.get("turns") or []],
            cross_exam=(
                CrossExam.model_validate(data["cross_exam"])
                if data.get("cross_exam") else None
            ),
            report_data=dict(data.get("report_data") or {}),
            narrative=dict(data.get("narrative") or {}),
            followup_used=bool(data.get("followup_used", False)),
            error=data.get("error", ""),
        )


class ChatProvider(Protocol):
    def chat_json(self, messages: Any, schema: Any, **kwargs: Any) -> Any: ...


class Tools(Protocol):
    def check_resume_quality(self, text: str) -> dict[str, Any]: ...
    def match_competencies(self, competencies: Sequence[Mapping[str, Any]]) -> dict[str, Any]: ...
    def aggregate_scores(self, turns: Any, weights: Any) -> dict[str, Any]: ...
    def merge_cross_exam(self, scores: Sequence[float]) -> dict[str, Any]: ...
    def pick_questions(
        self, competencies: Sequence[str], agent: str, count: int, seed: int | None = None,
        industry: str | None = None,
    ) -> list[dict[str, Any]]: ...
    def detect_industry(self, jd_text: str) -> str: ...


class Orchestrator:
    """驱动一次面试的状态机。模式::

        session = Orchestrator(client, tools).start(resume, jd, role, config)
        question = session.current_question
        session = Orchestrator(client, tools).answer(session, "候选人回答")
    """

    def __init__(self, llm: ChatProvider, tools: Tools, config: InterviewConfig | None = None) -> None:
        self._llm = llm
        self._tools = tools
        self._config = config or InterviewConfig()
        # 预取线程常驻：用户读题、打字期间在后台跑出题调用，提交时结果已就绪。
        self._prefetch_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prefetch")
        atexit.register(self.close)

    def close(self) -> None:
        """释放已结束会话的预取线程。"""
        atexit.unregister(self.close)
        self._prefetch_pool.shutdown(wait=False, cancel_futures=True)

    # ---------- 入口 ----------

    def start(self, resume_text: str, jd_text: str, role_title: str) -> InterviewSession:
        session = InterviewSession(
            resume_text=resume_text.strip(),
            jd_text=jd_text.strip(),
            role_title=role_title.strip() or "目标岗位",
        )
        try:
            session.phase = Phase.PARSE_RESUME
            quality = self._tools.check_resume_quality(session.resume_text)
            session.profile = resume.analyze_resume(self._llm, session.resume_text, quality)

            session.phase = Phase.ANALYZE_JD
            session.competency_model = jd.analyze_jd(
                self._llm, session.jd_text, session.role_title, session.profile
            )

            session.phase = Phase.PLAN
            match = self._tools.match_competencies(
                [c.model_dump() for c in session.competency_model.competencies]
            )
            session.radar = match.get("radar", [])
            session.gaps = match.get("gaps", [])
            session.industry = self._resolve_industry(session)
            session.plan = self._build_plan(session)

            session.phase = Phase.INTERVIEW
            self._ask_next_question(session)
            self.prefetch_next_question(session)
        except Exception as exc:  # 面向用户的中文错误
            session.error = _friendly_error(exc)
            session.phase = Phase.IDLE
        return session

    def prefetch_next_question(self, session: InterviewSession) -> None:
        """在用户阅读/作答当前题时，后台预先生成下一题。

        出题不依赖候选人本轮的作答，因此可以提前算好；提交回答时只需等打分。
        失败或过期一律静默降级为同步出题，不影响正确性。
        """
        if session.plan is None or session.current_question is None:
            return
        index = session.slot_index
        if index + 1 >= len(session.plan.slots):
            return  # 当前是最后一题，没有下一题可预取
        pending = session.prefetched
        if pending is not None and pending[0] == index:
            return  # 本题的下一题已在预取中
        if pending is not None:
            pending[1].cancel()
        # 这里就把参数全部取成不可变量：预取线程运行时 session 可能已被推进，
        # 直接读 session.slot_index 会算错槽位。
        slot = session.plan.slots[index + 1]
        asked = [turn.question for turn in session.turns]
        asked = [*asked, session.current_question.text]
        profile = session.profile
        role_title = session.role_title
        industry = session.industry
        bank = self._bank_hints(session, slot)
        session.prefetched = (
            index,
            self._prefetch_pool.submit(
                lambda: (slot, self._generate_question(slot, profile, role_title, industry, bank, asked))
            ),
        )

    def _take_prefetched(
        self, session: InterviewSession
    ) -> tuple[Slot | None, Question | None] | None:
        """取走与当前槽位匹配的预取结果；已过期或失败则返回 None。"""
        pending = session.prefetched
        session.prefetched = None
        if pending is None or pending[0] != session.slot_index:
            return None
        future = pending[1]
        try:
            # 用户答得太快时预取可能没跑完，等它仍比重新发一次请求快。
            return future.result(timeout=60)
        except Exception:
            return None

    def answer(self, session: InterviewSession, answer_text: str) -> InterviewSession:
        """提交一次回答，推进到下一题或进入下一阶段。"""
        if session.current_question is None:
            session.error = "当前没有待回答的问题"
            return session

        session.error = ""
        verdict = intent.check_answer(answer_text)
        if not verdict.valid:
            # 非答题内容（报错反馈、测试吐槽、误触）：不打分、不推进，直接退回重填。
            session.error = verdict.message
            return session

        try:
            slot = self._current_slot(session)
            last_slot = self._is_last_slot(session)
            bank = self._bank_hints(session, slot)
            asked = [turn.question for turn in session.turns]

            def score_job() -> TurnDecision:
                current = session.current_question
                assert current is not None  # answer() 入口已校验
                return interviewers.score(
                    self._llm,
                    slot,
                    session.profile,  # type: ignore[arg-type]
                    session.role_title,
                    last_question=current.text,
                    last_answer=answer_text.strip(),
                    rubric=current.rubric.criteria,
                    industry=session.industry,
                    bank_questions=bank,
                    asked_questions=asked,
                )

            def question_job() -> tuple[Slot | None, Question | None]:
                # 预取命中时这一步几乎不花时间：用户读题打字的工夫已经算好了。
                prefetched = self._take_prefetched(session)
                if prefetched is not None:
                    return prefetched
                # 并行出题早于本轮 Turn 落库，必须手动带上刚答完的这道题，
                # 否则出题模型看不到它，很容易换个说法再问一遍。
                current = session.current_question
                assert current is not None
                return self._plan_next_question(session, [*asked, current.text])

            # 打分与出题互不依赖，并行发起：单题耗时从「两次串行」降到「较慢的那次」。
            if last_slot:
                decision = score_job()
                plan = None
            else:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    score_future = pool.submit(score_job)
                    plan_future = pool.submit(question_job)
                    decision = score_future.result()
                    plan = plan_future.result()
            score = decision.score or evaluator.evaluate(
                self._llm, session.current_question, answer_text.strip()
            )

            session.turns.append(
                Turn(
                    slot_index=session.slot_index,
                    agent=session.current_agent,
                    question=session.current_question.text,
                    answer=answer_text.strip(),
                    score=score,
                    is_followup=session.followup_used,
                )
            )

            if self._should_followup(session, decision):
                session.followup_used = True
                session.current_question = _followup_question(session.current_question, decision)
                self.prefetch_next_question(session)
                return session

            session.followup_used = False
            session.slot_index += 1
            if session.slot_index >= len(session.plan.slots):  # type: ignore[union-attr]
                self._finish(session)
            elif plan is not None:
                self._apply_question(session, plan)
            else:
                self._ask_next_question(session)
            self.prefetch_next_question(session)
        except Exception as exc:
            session.error = _friendly_error(exc)
        return session

    def retry(self, session: InterviewSession) -> InterviewSession:
        """上次出题或复盘失败后，从当前阶段重试一次，避免用户只能重开面试。"""
        session.error = ""
        try:
            if session.phase in {Phase.EVALUATE, Phase.REPORT, Phase.DONE}:
                self._evaluate_and_report(session)
            elif session.phase == Phase.CROSS_EXAM:
                self._finish(session)
            elif session.phase == Phase.INTERVIEW:
                if session.current_question is None and session.plan is not None:
                    self._ask_next_question(session)
                if session.current_question is None:
                    session.error = "仍然没有拿到题目，请稍后再试或重新开始面试"
                else:
                    self.prefetch_next_question(session)
        except Exception as exc:
            session.error = _friendly_error(exc)
        return session

    # ---------- 内部 ----------

    def _resolve_industry(self, session: InterviewSession) -> str:
        """配置指定了行业就用指定的；「自动」则从 JD 关键词推断。"""
        configured = (self._config.industry or "").strip()
        if configured and configured not in {"自动", "通用"}:
            return configured
        try:
            return self._tools.detect_industry(session.jd_text) or "通用"
        except Exception:
            return "通用"

    def _bank_hints(self, session: InterviewSession, slot: Slot) -> list[str]:
        """取同行业、同角色的题库题目作为参考，失败时静默降级为空。

        以「能力 + 已出过的题数」做种子：同一轮反复重试拿到的参考题一致，
        但下一题会换一批，避免面试官在两轮里引用同一组参考题而问出雷同的问题。
        """
        count = self._config.bank_questions_per_slot
        if count <= 0:
            return []
        try:
            picked = self._tools.pick_questions(
                [slot.competency],
                slot.agent,
                count,
                seed=zlib.crc32(f"{slot.competency}:{len(session.turns)}".encode("utf-8")),
                industry=session.industry,
            )
        except Exception:
            return []
        return [str(q.get("text", "")).strip() for q in picked if q.get("text")]

    def _build_plan(self, session: InterviewSession) -> InterviewPlan:
        assert session.competency_model is not None
        ranked = sorted(
            session.competency_model.competencies,
            key=lambda c: (c.required_level - c.resume_level, c.weight),
            reverse=True,
        )
        names = [c.name for c in ranked]
        count = max(3, min(self._config.max_questions, len(ranked) * 2))
        cycle = self._config.agent_cycle
        used: dict[AgentName, set[str]] = {agent: set() for agent in cycle}
        slots: list[Slot] = []
        for position in range(count):
            agent = cycle[position % len(cycle)]
            competency = _next_competency(names, used[agent], cycle.index(agent))
            used[agent].add(competency)
            slots.append(
                Slot(
                    agent=agent,
                    competency=competency,
                    focus=_focus_for(agent, competency, position),
                )
            )
        return InterviewPlan(slots=slots)

    def _current_slot(self, session: InterviewSession) -> Slot:
        assert session.plan is not None
        return session.plan.slots[session.slot_index]

    def _is_last_slot(self, session: InterviewSession) -> bool:
        assert session.plan is not None
        return session.slot_index >= len(session.plan.slots) - 1

    def _ask_next_question(self, session: InterviewSession) -> None:
        slot = self._current_slot(session)
        asked = [turn.question for turn in session.turns]
        question = self._generate_question(
            slot,
            session.profile,  # type: ignore[arg-type]
            session.role_title,
            session.industry,
            self._bank_hints(session, slot),
            asked,
        )
        session.current_agent = slot.agent
        session.current_question = question
        if question is None:
            session.error = "面试官没有给出问题，请重试"

    def _generate_question(
        self,
        slot: Slot,
        profile: ResumeProfile | None,
        role_title: str,
        industry: str,
        bank: list[str],
        asked: list[str],
    ) -> Question | None:
        """出题并做一次去重重试。

        参数全部是值，不读 session：预取线程运行期间 session 可能已被推进。
        """
        if profile is None:
            return None
        avoid: list[str] = []
        fallback: tuple[float, Question] | None = None
        # 首次仍可能换个说法重复，把重复项明确告知后重出一次；再重复则取重复度最低的一版，避免卡住流程。
        for _ in range(2):
            text_question = interviewers.next_question(
                self._llm,
                slot,
                profile,
                role_title,
                industry=industry,
                bank_questions=bank,
                asked_questions=asked,
                avoid_questions=avoid,
            )
            if text_question is None:  # 模型没给出题：当次作废，重试一次
                continue
            text = text_question.text
            if not is_duplicate_question(text, asked):
                return text_question
            worst = max((question_similarity(text, previous) for previous in asked), default=0.0)
            if fallback is None or worst < fallback[0]:
                fallback = (worst, text_question)
            # 重复项连同原题一起告知，否则模型只看到自己的问法、不知该避开什么。
            conflicts = [
                previous
                for previous in asked
                if question_similarity(text, previous) >= DUPLICATE_THRESHOLD
            ]
            avoid = [text, *conflicts]
        return fallback[1] if fallback else None

    def _plan_next_question(
        self, session: InterviewSession, asked: list[str]
    ) -> tuple[Slot | None, Question | None]:
        """为下一个槽位现场出题（预取未命中时的兜底路径）。"""
        assert session.plan is not None
        next_index = session.slot_index + 1
        if next_index >= len(session.plan.slots):
            return None, None
        slot = session.plan.slots[next_index]
        return slot, self._generate_question(
            slot,
            session.profile,
            session.role_title,
            session.industry,
            self._bank_hints(session, slot),
            asked,
        )

    def _apply_question(self, session: InterviewSession, plan: tuple[Slot | None, Question | None]) -> None:
        slot, question = plan
        if slot is None:
            return
        session.current_agent = slot.agent
        session.current_question = question
        if question is None:
            # 提前出题失败不阻断流程：退回同步出题一次，仍失败才报错给用户。
            self._ask_next_question(session)

    def _should_followup(self, session: InterviewSession, decision: TurnDecision) -> bool:
        if not self._config.allow_followups or session.followup_used:
            return False
        if not decision.is_followup or decision.question is None:
            return False
        return True

    def _finish(self, session: InterviewSession) -> None:
        session.current_question = None
        if self._config.run_cross_exam and session.turns:
            session.phase = Phase.CROSS_EXAM
            self._run_cross_exam(session)
        self._evaluate_and_report(session)

    def _run_cross_exam(self, session: InterviewSession) -> None:
        """挑得分最低的一题，让三位面试官分别从各自视角打分，取中位数。"""
        worst_index = min(range(len(session.turns)), key=lambda i: session.turns[i].score.overall)
        worst = session.turns[worst_index]
        scores: dict[str, AnswerScore] = {}
        for agent in ("hr", "tech", "pressure"):
            scores[agent] = evaluator.cross_exam(self._llm, agent, worst.question, worst.answer)
        merged_value = self._tools.merge_cross_exam(
            [scores[a].overall for a in ("hr", "tech", "pressure")]
        )["merged"]
        merged = AnswerScore(
            dimensions={"交叉拷问": int(round(merged_value))},
            overall=int(round(merged_value)),
            evidence=worst.score.evidence,
            comment="；".join(
                f"{AGENT_LABELS[a]}：{scores[a].comment}" for a in ("hr", "tech", "pressure")
            ),
        )
        session.cross_exam = CrossExam(
            turn_index=worst_index, question=worst.question, scores=scores, merged=merged
        )
        session.turns[worst_index] = worst.model_copy(
            update={"score": worst.score.model_copy(update={"overall": merged.overall})}
        )

    def _evaluate_and_report(self, session: InterviewSession) -> None:
        session.phase = Phase.EVALUATE
        aggregate = self._tools.aggregate_scores(session.turn_records(), session.weights())
        session.report_data = {
            "role_title": session.role_title,
            "industry": session.industry,
            **aggregate,
            "turns": session.qa_pairs,
            "cross_exam": session.cross_exam.model_dump() if session.cross_exam else None,
        }

        session.phase = Phase.REPORT
        narrative = report.write_report(self._llm, session.report_data, session.qa_pairs)
        session.narrative = {
            "strengths": narrative.strengths,
            "improvements": narrative.improvements,
            "action_plan": narrative.action_plan,
            "sample_answer": narrative.sample_answer,
        }
        session.report_data.update(session.narrative)
        session.phase = Phase.DONE


def _next_competency(names: list[str], used: set[str], offset: int) -> str:
    """给某个面试官挑还没问过的能力；都问过了再按排名轮转。

    能力数少于考题数时（JD 只提炼出 3 个能力），若简单取模，同一位面试官
    会在两轮里问同一个能力，用户会觉得「技术面试官只会问那一件事」。
    """
    ordered = names[offset:] + names[:offset]
    for name in ordered:
        if name not in used:
            return name
    return ordered[len(used) % len(ordered)]


def _focus_for(agent: AgentName, competency: str, position: int) -> str:
    if agent == "hr":
        return f"从候选人的真实动机与稳定性出发，考察「{competency}」"
    if agent == "tech":
        return f"结合简历中的项目细节深挖「{competency}」，要求给出取舍与依据"
    return f"用质疑与情境压力检验「{competency}」是否站得住"


def _followup_question(current: Question, decision: TurnDecision) -> Question:
    """把面试官给的追问包装成题目；没有新题就沿用追问线索。"""
    if decision.question is not None:
        return decision.question
    return current.model_copy(
        update={"text": current.followup_hint or f"请针对刚才的回答再补充细节：{current.text}"}
    )


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, ToolError):
        return f"工具服务出错：{exc}"
    text = str(exc)
    if "API key" in text or "Unauthorized" in text or "401" in text:
        return "大模型鉴权失败：请检查 API Key 是否正确、是否还有额度"
    if "timed out" in text.lower() or "timeout" in text.lower():
        return "大模型响应超时，请稍后重试"
    return f"出错了：{text[:200]}"
