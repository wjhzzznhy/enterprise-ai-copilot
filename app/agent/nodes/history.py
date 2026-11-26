"""历史查询分支：业务事实必须查数据库，不能靠对话窗口或 LLM 记忆回答。

tool_execution_logs 是执行过程的事实来源（tickets 只是业务结果投影），
所以历史查询直接读执行记录，并由 Service 的 describe_log 转成可序列化摘要。
"""

import uuid
from typing import Any

from langgraph.runtime import Runtime

from app.agent.context import AgentRuntimeContext
from app.agent.state import AgentState
from app.core.exceptions import ExternalServiceError


async def history_node(state: AgentState, runtime: Runtime[AgentRuntimeContext]) -> dict[str, Any]:
    service = runtime.context.ticket_service
    if service is None:
        raise ExternalServiceError("历史查询依赖的执行记录服务未初始化")

    conversation_id = uuid.UUID(str(state.get("conversation_id")))
    logs = await service.list_execution_logs(conversation_id)
    # 只取最近 5 条：State 要进 Checkpoint，避免把整张表塞进去
    summaries = [service.describe_log(log) for log in logs[:5]]
    return {
        "answer": f"该会话共 {len(logs)} 条执行记录，最近 {len(summaries)} 条已列出。",
        "tool_result": {"executions": summaries},
        "error": None,
    }
