"""导出文件名的格式与清洗规则。"""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from ui.report import build_export_name

TODAY = datetime(2026, 12, 1)


def _session(role_title: str) -> SimpleNamespace:
    return SimpleNamespace(role_title=role_title)


def test_export_name_contains_role_and_date():
    name = build_export_name(_session("后端开发实习生"), today=TODAY)
    assert name == "面面俱到_后端开发实习生_复盘报告_20261201"


@pytest.mark.parametrize(
    "raw",
    [
        "后端/开发:实习*生?",
        '后端<开发>实习"生|',
        "后端\\开发\t实习生",
    ],
)
def test_export_name_removes_windows_invalid_chars(raw: str):
    name = build_export_name(_session(raw), today=TODAY)
    assert name == "面面俱到_后端开发实习生_复盘报告_20261201"
    assert not set(name) & set('<>:"/\\|?*')


def test_export_name_falls_back_when_role_is_blank():
    assert build_export_name(_session("  / :  "), today=TODAY) == (
        "面面俱到_目标岗位_复盘报告_20261201"
    )


def test_export_name_truncates_overlong_role():
    name = build_export_name(_session("岗" * 50), today=TODAY)
    assert name == f"面面俱到_{'岗' * 20}_复盘报告_20261201"
