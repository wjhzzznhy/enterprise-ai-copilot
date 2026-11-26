"""操作分支：把结构化计划交给 TicketService 执行。

工程约束：
1. 本节点不直接写库、不拼 SQL，只把 State 里的 JSON 计划翻译成 Pydantic 契约；
2. 幂等键由 TicketService 在服务端派生，模型/客户端都无法指定；
3. 缺少结构化参数时明确返回 error 并要求补充，绝不"猜"参数创建工单——
   有副作用的操作猜错比不执行更糟；
4. AppError（用户不存在、会话越权、幂等冲突等）原样向上抛，由 API 的统一
   异常处理器转成固定错误码响应，节点不吞异常、不伪造成功。
"""

import uuid
from typing import Any

from langgraph.runtime import Runtime

from app.agent.context import AgentRuntimeContext
from app.agent.state import AgentState
from app.core.exceptions import ExternalServiceError
from app.models.enums import TicketPriority
from app.schemas.ticket import TicketCreate

_MISSING_PLAN_MESSAGE = "创建工单缺少结构化参数，请提供 title、service_name 后重试。"


async def operation_node(
    state: AgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, Any]:
    plan = state.get("operation_plan")
    if not plan:
        return {
            "answer": _MISSING_PLAN_MESSAGE,
            "tool_result": None,
            "error": "missing_operation_plan",
        }

    service = runtime.context.ticket_service
    if service is None:
        raise ExternalServiceError("工单服务未初始化，无法执行有副作用的操作")

    payload = TicketCreate(
        conversation_id=uuid.UUID(str(state.get("conversation_id"))),
        created_by=uuid.UUID(str(state.get("user_id"))),
        title=str(plan["title"]),
        description=str(plan.get("description", "")),
        service_name=str(plan["service_name"]),
        priority=TicketPriority(str(plan.get("priority", TicketPriority.MEDIUM.value))),
    )
    ticket = await service.create_ticket(payload)

    # 只返回可序列化的投影，ORM 对象绝不进入 State
    return {
        "answer": f"故障工单已创建：{ticket.ticket_no}",
        "tool_result": {
            "ticket_id": str(ticket.id),
            "ticket_no": ticket.ticket_no,
            "status": ticket.status,
        },
        "error": None,
    }
