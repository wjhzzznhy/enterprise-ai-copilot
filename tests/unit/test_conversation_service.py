import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.repositories.user import UserRepository
from app.schemas.conversation import ConversationCreate
from app.services.conversation import ConversationService


async def test_conversation_service_create_get_and_list(db_session: AsyncSession):
    user = await UserRepository(db_session).create(username="alice", display_name="Alice")
    await db_session.commit()
    service = ConversationService(db_session)

    conv = await service.create(ConversationCreate(user_id=user.id, title="Redis 故障"))

    assert (await service.get(conv.id)).title == "Redis 故障"
    assert len(await service.list_by_user(user.id)) == 1


async def test_conversation_service_rejects_unknown_user(db_session: AsyncSession):
    with pytest.raises(NotFoundError):
        await ConversationService(db_session).create(
            ConversationCreate(user_id=uuid.uuid4())
        )


async def test_conversation_service_rejects_unknown_id(db_session: AsyncSession):
    with pytest.raises(NotFoundError):
        await ConversationService(db_session).get(uuid.uuid4())
