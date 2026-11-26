import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    user_id: uuid.UUID
    title: str = Field(default="新会话", max_length=256)


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    # 工作流线程映射，由 conversation_id 经 UUIDv5 派生；历史会话可能为 None
    thread_id: str | None = None
    created_at: datetime
