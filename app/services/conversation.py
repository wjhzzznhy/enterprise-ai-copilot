import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import Conversation
from app.repositories.conversation import ConversationRepository
from app.repositories.user import UserRepository
from app.schemas.conversation import ConversationCreate


class ConversationService:
    """业务会话服务。

    不依赖 FastAPI Request / Response，可在 API、Agent 节点、测试中复用。
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._conversations = ConversationRepository(session)
        self._users = UserRepository(session)

    async def create(self, payload: ConversationCreate) -> Conversation:
        user = await self._users.get(payload.user_id)
        if user is None:
            raise NotFoundError(f"用户 {payload.user_id} 不存在")
        conversation = await self._conversations.create(
            user_id=payload.user_id, title=payload.title
        )
        # 事务由请求级 Unit of Work 统一提交；Service 只 flush
        await self._session.flush()
        return conversation

    async def get(self, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"会话 {conversation_id} 不存在")
        return conversation

    async def list_by_user(self, user_id: uuid.UUID, limit: int = 20) -> Sequence[Conversation]:
        return await self._conversations.list_by_user(user_id, limit=limit)
