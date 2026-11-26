"""工单直连接口（W3 垂直切片）。

用途：
- 让"创建工单"这条链路先脱离 Agent 独立跑通并被测试（幂等、归属、错误码）；
- W4 接入审批后，有副作用的操作改走图的 interrupt 分支，本接口保留用于
  可靠性回归测试与运维补单。

created_by 目前来自请求体（本地演示身份），生产必须由认证上下文给出。
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_ticket_service
from app.models import Ticket
from app.schemas.ticket import TicketCreate, TicketRead
from app.services.ticket import TicketService

router = APIRouter(prefix="/tickets", tags=["tickets"])

TicketServiceDep = Annotated[TicketService, Depends(get_ticket_service)]


@router.post("", response_model=TicketRead, status_code=201)
async def create_ticket(payload: TicketCreate, service: TicketServiceDep) -> Ticket:
    return await service.create_ticket(payload)


@router.get("/{ticket_id}", response_model=TicketRead)
async def get_ticket(ticket_id: uuid.UUID, service: TicketServiceDep) -> Ticket:
    return await service.get_ticket(ticket_id)
