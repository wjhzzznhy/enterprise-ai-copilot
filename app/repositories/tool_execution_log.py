import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ToolExecutionLog


class ToolExecutionLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, log_id: uuid.UUID) -> ToolExecutionLog | None:
        return await self._session.get(ToolExecutionLog, log_id)

    async def get_by_idempotency_key(self, key: str) -> ToolExecutionLog | None:
        result = await self._session.execute(
            select(ToolExecutionLog).where(ToolExecutionLog.idempotency_key == key)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        idempotency_key: str,
        conversation_id: uuid.UUID,
        initiated_by: uuid.UUID,
        tool_name: str,
        tool_input: dict[str, Any],
        status: str,
    ) -> ToolExecutionLog:
        entity = ToolExecutionLog(
            idempotency_key=idempotency_key,
            conversation_id=conversation_id,
            initiated_by=initiated_by,
            tool_name=tool_name,
            tool_input=tool_input,
            status=status,
        )
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def list_by_conversation(
        self, conversation_id: uuid.UUID, limit: int = 50
    ) -> Sequence[ToolExecutionLog]:
        """历史查询场景：从数据库事实记录取，不依赖 LLM 摘要或对话窗口。"""
        result = await self._session.execute(
            select(ToolExecutionLog)
            .where(ToolExecutionLog.conversation_id == conversation_id)
            .order_by(ToolExecutionLog.created_at.desc())
            .limit(limit)
        )
        return result.scalars().all()
