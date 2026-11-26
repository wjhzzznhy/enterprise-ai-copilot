"""AgentRunner：图与 API 之间唯一的调用入口。

API 层只负责构造初始 State、传入当前请求的 Service、把结果转成响应模型；
它不知道节点名称、分支规则，也不需要 import langgraph。
这样 W4 加 interrupt / W5 加 MCP 时，API 层基本不用改。
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import cast

from langchain_core.runnables import RunnableConfig
from langgraph.types import StateSnapshot

from app.agent.context import AgentRuntimeContext
from app.agent.graph import CompiledAgentGraph, get_agent_graph
from app.agent.state import AgentState
from app.services.ticket import TicketService


@dataclass(frozen=True, slots=True)
class AgentRunner:
    graph: CompiledAgentGraph

    def _config(self, thread_id: str) -> RunnableConfig:
        # thread_id 是唯一的线程定位符；request_id 只出现在 State 里做追踪，
        # 不参与 Checkpoint 寻址，避免同一次请求多次节点调用互相覆盖。
        return {"configurable": {"thread_id": thread_id}}

    async def invoke(self, state: AgentState, *, ticket_service: TicketService) -> AgentState:
        """执行图并返回最终 State。

        context 放的是请求级 Service（不可序列化），State 放的是可序列化事实；
        两者分离是 LangGraph Checkpoint 能正常工作的前提。
        """
        result = await self.graph.ainvoke(
            state,
            config=self._config(state["thread_id"]),
            context=AgentRuntimeContext(ticket_service=ticket_service),
        )
        return cast(AgentState, result)

    async def snapshot(self, thread_id: str) -> StateSnapshot | None:
        """读取线程当前 Checkpoint，供测试与 W4 审批恢复使用。"""
        return await self.graph.aget_state(self._config(thread_id))


@lru_cache(maxsize=1)
def get_agent_runner() -> AgentRunner:
    return AgentRunner(graph=get_agent_graph())
