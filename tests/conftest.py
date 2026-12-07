"""共享 fixture。"""

from __future__ import annotations

import pytest

from agent.state import FinalReport
from agent.store import MemoryStore
from tests.fakes import FakeLLM, default_responses


@pytest.fixture(autouse=True)
def local_store(monkeypatch):
    """测试永不连真实 Turso：每个用例拿到一个全新的内存存储。"""
    import interview_api

    store = MemoryStore()
    monkeypatch.setattr(interview_api, "build_store", lambda: store)
    return store


def pytest_addoption(parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="重新生成 tests/fixtures/golden 下的快照",
    )


RESUME_TEXT = """\
教育背景：广东工业大学 软件工程 本科 2022-2026
实习经历：某互联网公司 后端开发实习 2025.07-2025.09
项目经历：校园二手交易平台，负责订单模块
技术栈：Python、FastAPI、MySQL、Redis
项目成果：接口平均响应从 800ms 降到 120ms，日活 3000 人
"""

JD_TEXT = """\
后端开发实习生
职责：参与交易系统后端开发，负责接口设计与性能优化。
要求：熟悉 Python 与常见 Web 框架；理解数据库与缓存；能独立定位线上问题。
"""


def build_fake_llm(questions: int = 20) -> FakeLLM:
    """出题与打分分成两次调用：Question 按顺序取题，TurnDecision 只给分。"""
    from agent.state import Question, TurnDecision

    responses = default_responses()
    responses[Question] = [_question(i) for i in range(questions)]
    responses[TurnDecision] = {
        "score": {"dimensions": {"系统设计": 3}, "overall": 3, "evidence": "原文", "comment": "尚可"},
        "question": None,
        "is_followup": False,
    }
    responses[FinalReport] = {
        "overall_score": 3.0,
        "dimensions": {"系统设计": 3.0},
        "verdict": "基本达标",
        "strengths": ["表达有结构"],
        "improvements": ["缺少量化"],
        "action_plan": ["准备三个项目故事", "补齐性能指标", "练习追问场景"],
        "sample_answer": "按 STAR 结构回答，先讲背景再讲结果。",
    }
    return FakeLLM(responses)


TOPICS = [
    "讲讲你负责的订单模块是怎么防止重复下单的？",
    "压测时 QPS 从 200 提到 900，具体做了哪些优化？",
    "缓存和数据库不一致时你怎么处理？",
    "线上故障你怎么快速定位根因？",
    "你平时怎么写单元测试保证代码质量？",
    "接口设计时你怎么做参数校验和错误码约定？",
    "Redis 缓存击穿和雪崩你分别怎么应对？",
    "如果让你重新设计这个系统，你会改哪一处？",
]


def _question(index: int) -> dict:
    return {
        "text": f"第 {index} 个问题：{TOPICS[index % len(TOPICS)]}",
        "competency": "系统设计",
        "rubric": {"criteria": ["讲到背景", "讲到结果"], "good_looks_like": "有量化结果"},
        "followup_hint": "追问一下数据来源",
    }


@pytest.fixture
def fake_llm() -> FakeLLM:
    return build_fake_llm()


@pytest.fixture
def resume_text() -> str:
    return RESUME_TEXT


@pytest.fixture
def jd_text() -> str:
    return JD_TEXT
