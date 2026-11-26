"""确定性意图分类的规则测试。

为什么先测规则而不是直接测图：
- 路由错一次就可能触发有副作用的工单创建，必须把边界用法例固定住；
- 纯函数测试不需要数据库，任何人在任何环境都能复现。
"""

import pytest

from app.agent.intents import detect_intent


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Redis 经常连接超时，应该怎么排查？", "knowledge"),
        ("查询 Redis 当前服务状态", "status"),
        ("Redis 连接超时，创建故障工单", "ticket"),
        ("根据故障文档和当前服务状态生成分析报告", "analysis"),
        ("上次创建工单为什么失败？", "history"),
        ("查看之前的执行记录", "history"),
        ("随便说点什么", "knowledge"),
    ],
)
def test_detect_intent(text: str, expected: str) -> None:
    assert detect_intent(text) == expected


def test_history_wins_over_ticket_creation() -> None:
    """同一句话同时命中"创建工单"和"上次"时必须归历史，避免误触发副作用。"""
    assert detect_intent("上次创建的工单为什么失败") == "history"
