"""意图分类节点：把用户输入转成 state["intent"]。"""

from typing import Any

from app.agent.intents import detect_intent
from app.agent.state import AgentState


async def classify_intent_node(state: AgentState) -> dict[str, Any]:
    """只写 intent 一个通道，其他状态原样保留。

    当前是规则实现；替换为 LLM 分类时，本节点的输入输出契约不变。
    """
    return {"intent": detect_intent(state.get("user_input", ""))}
