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

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        title: str = "新会话",
        conversation_id: uuid.UUID | None = None,
        thread_id: str | None = None,
    ) -> Conversation:
        """创建会话。

        正式路径由 Service 同时传入 conversation_id 与 thread_id：
        derive_thread_id(conversation_id) 是稳定映射，必须在同一处完成，
        否则调用方拿到 id 后忘了写 thread_id，就会出现"可派生但未落库"的不一致。
        直接调用 Repository 的底层测试可只传 user_id（thread_id 留空）。
        """
        entity = Conversation(
            id=conversation_id or uuid.uuid4(),
            user_id=user_id,
            title=title,
            thread_id=thread_id,
        )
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
