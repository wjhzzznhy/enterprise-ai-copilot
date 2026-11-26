"""会话与会话内历史查询。

业务事实（会话、工单、执行记录）与工作流 Checkpoint 分离：
这里读的是数据库里的执行记录，不是 LangGraph 的消息窗口或 LLM 摘要。
"""

import uuid
from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_conversation_service, get_ticket_service
from app.models import Conversation, Ticket, ToolExecutionLog
from app.schemas.conversation import ConversationCreate, ConversationRead
from app.schemas.ticket import TicketRead, ToolExecutionLogRead
from app.services.conversation import ConversationService
from app.services.ticket import TicketService

router = APIRouter(prefix="/conversations", tags=["conversations"])

ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]
TicketServiceDep = Annotated[TicketService, Depends(get_ticket_service)]


@router.post("", response_model=ConversationRead, status_code=201)
async def create_conversation(
    payload: ConversationCreate, service: ConversationServiceDep
) -> Conversation:
    return await service.create(payload)


@router.get("/{conversation_id}", response_model=ConversationRead)
async def get_conversation(
    conversation_id: uuid.UUID, service: ConversationServiceDep
) -> Conversation:
    return await service.get(conversation_id)


@router.get("/{conversation_id}/tickets", response_model=list[TicketRead])
async def list_tickets(conversation_id: uuid.UUID, service: TicketServiceDep) -> Sequence[Ticket]:
    return await service.list_tickets(conversation_id)


@router.get("/{conversation_id}/executions", response_model=list[ToolExecutionLogRead])
async def list_executions(
    conversation_id: uuid.UUID, service: TicketServiceDep
) -> Sequence[ToolExecutionLog]:
    return await service.list_execution_logs(conversation_id)
