import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, conversation_id: uuid.UUID) -> Conversation | None:
        return await self._session.get(Conversation, conversation_id)

    async def create(self, *, user_id: uuid.UUID, title: str = "新会话") -> Conversation:
        entity = Conversation(user_id=user_id, title=title)
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def list_by_user(self, user_id: uuid.UUID, limit: int = 20) -> Sequence[Conversation]:
        result = await self._session.execute(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.created_at.desc())
            .limit(limit)
        )
        return result.scalars().all()
