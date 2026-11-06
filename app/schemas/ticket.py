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
    # 不传时由 Service 依据业务参数生成稳定键；客户端传值仅用于测试与演示
    idempotency_key: str | None = Field(default=None, max_length=128)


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
