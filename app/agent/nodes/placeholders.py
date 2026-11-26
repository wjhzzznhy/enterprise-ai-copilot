"""W3 阶段的只读占位分支。

为什么保留占位节点而不是先不接边：
- 五类场景的路由拓扑在 W3 就要定型，W5/W6 只需替换节点内部实现；
- 占位回答明确说明能力边界，不编造"已接入 RAG / MCP"的假象；
  演示与简历都只能写已实现的部分。

这些节点无副作用，不需要 Runtime.context。
"""

from app.agent.state import AgentState

_KNOWLEDGE_PLACEHOLDER = "知识库尚未建立索引（RAG 计划 W6 接入），当前无法给出带引用的答案。"
_STATUS_PLACEHOLDER = "服务状态查询尚未接入 MCP 工具（计划 W5 接入），当前不返回编造的状态值。"
_ANALYSIS_PLACEHOLDER = "综合分析需要 RAG 证据与 MCP 状态数据，当前尚未接入，无法生成分析报告。"


async def knowledge_node(state: AgentState) -> AgentState:
    return {"answer": _KNOWLEDGE_PLACEHOLDER, "tool_result": None, "error": None}


async def status_node(state: AgentState) -> AgentState:
    return {"answer": _STATUS_PLACEHOLDER, "tool_result": None, "error": None}


async def analysis_node(state: AgentState) -> AgentState:
    return {"answer": _ANALYSIS_PLACEHOLDER, "tool_result": None, "error": None}
