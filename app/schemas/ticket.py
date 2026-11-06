import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import TicketPriority


class TicketCreate(BaseModel):
    conversation_id: uuid.UUID
    created_by: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    service_name: str = Field(min_length=1, max_length=128)
    priority: TicketPriority = TicketPriority.MEDIUM
    # 幂等键不接受客户端传入：客户端可控的 key 会造成越权重放。
    # 服务端由认证主体 + 业务参数派生；测试需要覆盖时走 Service 的显式关键字参数。


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ticket_no: str
    conversation_id: uuid.UUID
    created_by: uuid.UUID
    title: str
    description: str
    service_name: str
    priority: str
    status: str
    created_at: datetime


class ToolExecutionLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idempotency_key: str
    conversation_id: uuid.UUID
    tool_name: str
    tool_input: dict
    status: str
    tool_output: dict | None
    error_type: str | None
    attempts: int
    created_at: datetime
