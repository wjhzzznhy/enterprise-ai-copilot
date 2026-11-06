import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ExternalServiceError, NotFoundError
from app.models.enums import TicketPriority, TicketStatus, ToolExecutionStatus
from app.repositories.conversation import ConversationRepository
from app.repositories.tool_execution_log import ToolExecutionLogRepository
from app.repositories.user import UserRepository
from app.schemas.ticket import TicketCreate
from app.services.ticket import TOOL_NAME, TicketService, build_idempotency_key


async def seed(db_session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
    user = await UserRepository(db_session).create(username="alice", display_name="Alice")
    conv = await ConversationRepository(db_session).create(user_id=user.id, title="Redis 故障")
    await db_session.commit()
    return user.id, conv.id


def make_payload(
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    *,
    title: str = "Redis 连接超时",
    description: str = "连接池打满",
    service_name: str = "redis",
    priority: TicketPriority = TicketPriority.MEDIUM,
    idempotency_key: str | None = None,
) -> TicketCreate:
    return TicketCreate(
        conversation_id=conversation_id,
        created_by=user_id,
        title=title,
        description=description,
        service_name=service_name,
        priority=priority,
        idempotency_key=idempotency_key,
    )


def test_build_idempotency_key_is_stable_and_sensitive():
    ids = (uuid.uuid4(), uuid.uuid4())
    a = make_payload(*ids)
    assert build_idempotency_key(a) == build_idempotency_key(make_payload(*ids))
    assert build_idempotency_key(a) != build_idempotency_key(make_payload(*ids, title="另一故障"))


async def test_create_ticket_writes_ticket_and_execution_log(db_session: AsyncSession):
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)

    ticket = await service.create_ticket(make_payload(user_id, conv_id))

    assert ticket.ticket_no.startswith("INC-")
    assert ticket.status == TicketStatus.CREATED.value
    logs = await service.list_execution_logs(conv_id)
    assert len(logs) == 1
    assert logs[0].tool_name == TOOL_NAME
    assert logs[0].status == ToolExecutionStatus.SUCCEEDED.value
    assert logs[0].attempts == 1
    assert logs[0].tool_output is not None
    assert logs[0].tool_output["ticket_no"] == ticket.ticket_no
    assert service.describe_log(logs[0])["status"] == "succeeded"


async def test_repeated_request_replays_existing_ticket(db_session: AsyncSession):
    """同一请求重复提交：返回既有结果，不重复创建副作用。"""
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)

    first = await service.create_ticket(make_payload(user_id, conv_id))
    second = await service.create_ticket(make_payload(user_id, conv_id))

    assert second.id == first.id
    assert second.ticket_no == first.ticket_no
    assert await service.count_tickets(conv_id) == 1
    assert len(await service.list_execution_logs(conv_id)) == 1


async def test_explicit_idempotency_key_replays_existing_ticket(db_session: AsyncSession):
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)

    first = await service.create_ticket(
        make_payload(user_id, conv_id, idempotency_key="ticket:client-key")
    )
    second = await service.create_ticket(
        make_payload(user_id, conv_id, idempotency_key="ticket:client-key", title="被忽略的改动")
    )

    assert second.id == first.id
    assert await service.count_tickets(conv_id) == 1


async def test_different_payload_creates_new_ticket(db_session: AsyncSession):
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)

    await service.create_ticket(make_payload(user_id, conv_id))
    await service.create_ticket(make_payload(user_id, conv_id, title="MySQL 主从延迟"))

    assert await service.count_tickets(conv_id) == 2


async def test_concurrent_duplicate_is_guarded_by_unique_constraint(
    db_session: AsyncSession, monkeypatch
):
    """模拟两个并发请求都通过"先查再插"：第二个必须由唯一约束兜底并对账。"""
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)
    payload = make_payload(user_id, conv_id)
    first = await service.create_ticket(payload)

    original = ToolExecutionLogRepository.get_by_idempotency_key
    calls = {"n": 0}

    async def patched(self, key: str):
        calls["n"] += 1
        if calls["n"] == 1:
            return None
        return await original(self, key)

    monkeypatch.setattr(ToolExecutionLogRepository, "get_by_idempotency_key", patched)
    second = await service.create_ticket(payload)

    assert second.id == first.id
    assert await service.count_tickets(conv_id) == 1
    assert len(await service.list_execution_logs(conv_id)) == 1


async def test_in_flight_operation_is_conflict(db_session: AsyncSession):
    user_id, conv_id = await seed(db_session)
    key = build_idempotency_key(make_payload(user_id, conv_id))
    logs = ToolExecutionLogRepository(db_session)
    await logs.create(
        idempotency_key=key,
        conversation_id=conv_id,
        initiated_by=user_id,
        tool_name=TOOL_NAME,
        tool_input={},
        status=ToolExecutionStatus.RUNNING.value,
    )
    await db_session.commit()

    with pytest.raises(ConflictError):
        await TicketService(db_session).create_ticket(make_payload(user_id, conv_id))


async def test_succeeded_log_without_ticket_must_not_recreate(db_session: AsyncSession):
    """远端成功但本地记录不完整：只能报错对账，绝不能盲目重建工单。"""
    user_id, conv_id = await seed(db_session)
    key = build_idempotency_key(make_payload(user_id, conv_id))
    logs = ToolExecutionLogRepository(db_session)
    await logs.create(
        idempotency_key=key,
        conversation_id=conv_id,
        initiated_by=user_id,
        tool_name=TOOL_NAME,
        tool_input={},
        status=ToolExecutionStatus.SUCCEEDED.value,
    )
    await db_session.commit()

    with pytest.raises(ExternalServiceError):
        await TicketService(db_session).create_ticket(make_payload(user_id, conv_id))
    assert await TicketService(db_session).count_tickets(conv_id) == 0


async def test_unknown_user_is_rejected(db_session: AsyncSession):
    _, conv_id = await seed(db_session)
    with pytest.raises(NotFoundError):
        await TicketService(db_session).create_ticket(make_payload(uuid.uuid4(), conv_id))
