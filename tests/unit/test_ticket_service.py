import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models.enums import TicketPriority, TicketStatus, ToolExecutionStatus
from app.repositories.conversation import ConversationRepository
from app.repositories.tool_execution_log import ToolExecutionLogRepository
from app.repositories.user import UserRepository
from app.schemas.ticket import TicketCreate
from app.services.ticket import TOOL_NAME, TicketService, build_idempotency_key, build_ticket_no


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
) -> TicketCreate:
    return TicketCreate(
        conversation_id=conversation_id,
        created_by=user_id,
        title=title,
        description=description,
        service_name=service_name,
        priority=priority,
    )


def test_build_idempotency_key_is_stable_and_sensitive():
    ids = (uuid.uuid4(), uuid.uuid4())
    a = make_payload(*ids)
    assert build_idempotency_key(a) == build_idempotency_key(make_payload(*ids))
    assert build_idempotency_key(a) != build_idempotency_key(make_payload(*ids, title="另一故障"))


def test_build_ticket_no_is_a_pure_function_of_idempotency_key():
    """回归：业务单号只能是幂等键的纯函数，不能依赖调用时刻或随机数。

    旧实现把 datetime.now(UTC) 的日期拼进单号，却被「重放走 _resolve_existing
    快速路径直接返回既有工单」完全掩盖；直到跨天对账重建、日志归档后补录时，
    才会暴露同一业务操作对应两个编号。
    """
    key = build_idempotency_key(make_payload(uuid.uuid4(), uuid.uuid4()))

    first = build_ticket_no(key)

    assert first == build_ticket_no(key)
    assert first.startswith("INC-")
    assert len(first) <= 32  # 与 tickets.ticket_no 的 String(32) 对齐
    assert build_ticket_no("ticket:another-operation") != first


def test_build_ticket_no_is_independent_of_clock(monkeypatch):
    """把模块级 datetime 换成两个不同日期，单号仍必须一致。

    纯函数实现里模块根本没有 datetime 这个名字（raising=False 允许注入），
    两次结果必然相同；一旦有人重新读取「当前时间」，这条测试就会分叉报警。
    局限：只能拦住模块级 datetime，拦不住函数内 from-import 或 time.time()，
    所以前一条测试的「同键恒定」断言同样不可省。
    """
    from datetime import datetime as RealDatetime

    key = "ticket:fixed-key"

    class DayOne:
        @staticmethod
        def now(tz):
            return RealDatetime(2026, 11, 12, tzinfo=tz)

    class DayTwo:
        @staticmethod
        def now(tz):
            return RealDatetime(2027, 1, 1, tzinfo=tz)

    monkeypatch.setattr("app.services.ticket.datetime", DayOne, raising=False)
    day_one = build_ticket_no(key)
    monkeypatch.setattr("app.services.ticket.datetime", DayTwo, raising=False)
    day_two = build_ticket_no(key)

    assert day_one == day_two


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
    """Service 关键字参数仅供测试覆盖；公开 API 的 TicketCreate 不接受 idempotency_key。"""
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)

    first = await service.create_ticket(
        make_payload(user_id, conv_id), idempotency_key="ticket:internal-key"
    )
    second = await service.create_ticket(
        make_payload(user_id, conv_id, title="被忽略的改动"),
        idempotency_key="ticket:internal-key",
    )

    assert second.id == first.id
    assert await service.count_tickets(conv_id) == 1
    assert "idempotency_key" not in TicketCreate.model_fields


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


async def test_cannot_create_ticket_in_another_users_conversation(db_session: AsyncSession):
    user_id, _ = await seed(db_session)
    other = await UserRepository(db_session).create(username="bob", display_name="Bob")
    other_conv = await ConversationRepository(db_session).create(user_id=other.id)
    await db_session.commit()

    with pytest.raises(PermissionDeniedError):
        await TicketService(db_session).create_ticket(make_payload(user_id, other_conv.id))


async def test_idempotency_key_cannot_be_replayed_by_another_user(db_session: AsyncSession):
    """即使幂等键泄露，也不能用他人的键读取/劫持既有工单。"""
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)
    await service.create_ticket(make_payload(user_id, conv_id), idempotency_key="ticket:leaked")
    other = await UserRepository(db_session).create(username="bob", display_name="Bob")
    other_conv = await ConversationRepository(db_session).create(user_id=other.id)
    await db_session.commit()

    with pytest.raises(PermissionDeniedError):
        await service.create_ticket(
            make_payload(other.id, other_conv.id), idempotency_key="ticket:leaked"
        )


async def test_count_tickets_is_not_truncated_by_list_limit(db_session: AsyncSession):
    """列表查询 limit=50，计数必须走 SQL 聚合，不能静默截断。"""
    user_id, conv_id = await seed(db_session)
    service = TicketService(db_session)
    for i in range(51):
        await service.create_ticket(make_payload(user_id, conv_id, title=f"故障 #{i}"))

    assert await service.count_tickets(conv_id) == 51
    assert len(await service.list_tickets(conv_id)) == 50


def test_only_idempotency_constraint_is_treated_as_replay():
    """其他唯一约束冲突不能被误判为幂等并发并悄悄对账。"""
    from sqlalchemy.exc import IntegrityError

    from app.services.ticket import is_idempotency_conflict

    expected = IntegrityError(
        "stmt", {}, Exception("UNIQUE constraint failed: tool_execution_logs.idempotency_key")
    )
    other = IntegrityError("stmt", {}, Exception("UNIQUE constraint failed: tickets.ticket_no"))
    assert is_idempotency_conflict(expected)
    assert not is_idempotency_conflict(other)
