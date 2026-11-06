import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import ToolExecutionStatus, UserRole
from app.repositories.conversation import ConversationRepository
from app.repositories.tool_execution_log import ToolExecutionLogRepository
from app.repositories.user import UserRepository


async def test_user_repository_create_and_query(db_session: AsyncSession):
    repo = UserRepository(db_session)
    user = await repo.create(
        username="alice", display_name="Alice", role=UserRole.IT_SUPPORT
    )
    await db_session.commit()

    assert (await repo.get(user.id)) is not None
    found = await repo.get_by_username("alice")
    assert found is not None
    assert found.role == UserRole.IT_SUPPORT.value
    assert await repo.get_by_username("nobody") is None


async def test_user_repository_username_is_unique(db_session: AsyncSession):
    repo = UserRepository(db_session)
    await repo.create(username="alice", display_name="Alice")
    await db_session.commit()

    # Repository.create() 内部会 flush，冲突在 create() 时就抛出
    with pytest.raises(IntegrityError):
        await repo.create(username="alice", display_name="Alice 2")
    await db_session.rollback()


async def test_conversation_repository_lists_by_user(db_session: AsyncSession):
    users = UserRepository(db_session)
    alice = await users.create(username="alice", display_name="Alice")
    bob = await users.create(username="bob", display_name="Bob")
    conversations = ConversationRepository(db_session)
    await conversations.create(user_id=alice.id, title="会话 A")
    await conversations.create(user_id=bob.id, title="会话 B")
    await db_session.commit()

    alice_convs = await conversations.list_by_user(alice.id)
    assert len(alice_convs) == 1
    assert alice_convs[0].title == "会话 A"


async def test_tool_execution_log_idempotency_key_is_unique(db_session: AsyncSession):
    users = UserRepository(db_session)
    user = await users.create(username="alice", display_name="Alice")
    conversations = ConversationRepository(db_session)
    conv = await conversations.create(user_id=user.id)
    logs = ToolExecutionLogRepository(db_session)

    await logs.create(
        idempotency_key="ticket:same-key",
        conversation_id=conv.id,
        initiated_by=user.id,
        tool_name="create_incident_ticket",
        tool_input={},
        status=ToolExecutionStatus.RUNNING.value,
    )
    await db_session.commit()

    with pytest.raises(IntegrityError):
        await logs.create(
            idempotency_key="ticket:same-key",
            conversation_id=conv.id,
            initiated_by=user.id,
            tool_name="create_incident_ticket",
            tool_input={},
            status=ToolExecutionStatus.RUNNING.value,
        )
    await db_session.rollback()

    # 回滚后按 key 查到的仍应是第一次写入的那条
    found = await logs.get_by_idempotency_key("ticket:same-key")
    assert found is not None
