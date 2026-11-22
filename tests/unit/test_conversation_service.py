import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.repositories.user import UserRepository
from app.schemas.conversation import ConversationCreate
from app.services.conversation import ConversationService, derive_thread_id


def test_thread_id_is_stably_derived_from_conversation_id():
    """决策 D1：thread_id 必须是 conversation_id 的纯函数，且与业务 ID 分离。

    现在不加列、不建表，所以只测派生规则本身；阶段 3 落库后的回填值
    仍必须与本函数一致，否则阶段 6 已写入的 Checkpoint 会全部失联。
    """
    conv_id = uuid.uuid4()

    thread_id = derive_thread_id(conv_id)

    assert thread_id == derive_thread_id(conv_id)
    assert thread_id != str(conv_id)
    assert derive_thread_id(uuid.uuid4()) != thread_id


async def test_conversation_service_create_get_and_list(db_session: AsyncSession):
    user = await UserRepository(db_session).create(username="alice", display_name="Alice")
    await db_session.commit()
    service = ConversationService(db_session)

    conv = await service.create(ConversationCreate(user_id=user.id, title="Redis 故障"))

    assert (await service.get(conv.id)).title == "Redis 故障"
    assert len(await service.list_by_user(user.id)) == 1


async def test_conversation_service_rejects_unknown_user(db_session: AsyncSession):
    with pytest.raises(NotFoundError):
        await ConversationService(db_session).create(ConversationCreate(user_id=uuid.uuid4()))


async def test_conversation_service_rejects_unknown_id(db_session: AsyncSession):
    with pytest.raises(NotFoundError):
        await ConversationService(db_session).get(uuid.uuid4())
