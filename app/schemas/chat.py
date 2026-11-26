"""Chat API 的请求/响应契约。

分层要点：
- API 层只暴露经过定义的字段，不把 AgentState 原样返回给前端（W7 SSE 同理）；
- operation 是可选的结构化计划：没有它时操作分支只提示补参数，不创建工单；
- user_id 目前是本地演示身份，由请求体传入。W4 会改为可信认证上下文注入，
  模型自报的身份永远不能作为权限依据。
"""

import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import TicketPriority


class TicketOperationPayload(BaseModel):
    """创建工单的结构化参数（LLM 未来负责生成它，API 现在直接接收）。"""

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    service_name: str = Field(min_length=1, max_length=128)
    priority: TicketPriority = TicketPriority.MEDIUM


class ChatRequest(BaseModel):
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    message: str = Field(min_length=1, max_length=2000)
    operation: TicketOperationPayload | None = None


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    thread_id: str
    request_id: str
    intent: str
    answer: str
    tool_result: dict[str, Any] | None = None
    error: str | None = None
