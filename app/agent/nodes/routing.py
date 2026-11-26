"""条件边：根据 intent 决定下一个节点。

显式 path_map（在 graph.py 中传入）的作用：
- 让所有合法分支集中声明，拼错节点名会在编译期被发现；
- 兜底分支固定到 knowledge，未知意图不会落入"没有出边"的悬挂状态。
"""

from typing import Literal

from app.agent.state import AgentState

NextNode = Literal["knowledge", "status", "ticket", "analysis", "history"]

_VALID_INTENTS: frozenset[str] = frozenset({"knowledge", "status", "ticket", "analysis", "history"})


def route_by_intent(state: AgentState) -> NextNode:
    """路由函数只读 State，不做任何 IO。"""
    intent = state.get("intent", "knowledge")
    if intent in _VALID_INTENTS:
        # intent 已通过白名单校验，类型收窄由 Literal 表达
        return intent  # type: ignore[return-value]
    return "knowledge"
