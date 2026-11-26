"""聊天入口：HTTP → LangGraph → 统一响应。

API 层刻意不知道图里有哪些节点：只构造初始 State、传入请求级 Service、
把最终 State 投影成 ChatResponse。这样 W4 在图中加 interrupt、W5 换 MCP
执行通道时，这一层不需要跟着改。
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.agent.runner import get_agent_runner
from app.agent.state import AgentState
from app.api.dependencies import get_ticket_service
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.conversation import derive_thread_id
from app.services.ticket import TicketService

router = APIRouter(prefix="/chat", tags=["chat"])

TicketServiceDep = Annotated[TicketService, Depends(get_ticket_service)]


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest, request: Request, ticket_service: TicketServiceDep
) -> ChatResponse:
    thread_id = derive_thread_id(payload.conversation_id)
    state: AgentState = {
        "conversation_id": str(payload.conversation_id),
        "thread_id": thread_id,
        "request_id": request.state.request_id,
        "user_id": str(payload.user_id),
        "user_input": payload.message,
        "operation_plan": payload.operation.model_dump(mode="json") if payload.operation else None,
    }
    result = await get_agent_runner().invoke(state, ticket_service=ticket_service)

    # 只暴露契约字段，不把完整 State（含中间计划、内部错误）丢给前端
    return ChatResponse(
        conversation_id=payload.conversation_id,
        thread_id=thread_id,
        request_id=request.state.request_id,
        intent=result.get("intent", "knowledge"),
        answer=result.get("answer", ""),
        tool_result=result.get("tool_result"),
        error=result.get("error"),
    )
