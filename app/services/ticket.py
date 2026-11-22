"""工单业务服务：阶段 2 的幂等雏形。

边界说明（重要的面试点）：
- 当前阶段没有 MCP，创建工单由业务服务直接写库；
- tool_execution_logs 仍然完整记录这次"有副作用的操作"，
  使阶段 5/6 把这段直接写入替换为「审批 → MCP 调用 → 结果核验」时，
  幂等与审计逻辑不需要重写；
- 幂等唯一性最终由数据库唯一约束兜底，而不是"先查再插"的应用层判断。
"""

import hashlib
import json
import time
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models import Ticket, ToolExecutionLog
from app.models.enums import TicketStatus, ToolExecutionStatus
from app.repositories.conversation import ConversationRepository
from app.repositories.ticket import TicketRepository
from app.repositories.tool_execution_log import ToolExecutionLogRepository
from app.repositories.user import UserRepository
from app.schemas.ticket import TicketCreate

TOOL_NAME = "create_incident_ticket"
IDEMPOTENCY_CONSTRAINT = "uq_tool_execution_logs_idempotency_key"


def build_idempotency_key(payload: TicketCreate) -> str:
    """由业务参数生成稳定幂等键：同一请求重复提交必须得到同一个键。

    只纳入决定"这次业务操作是什么"的字段，包含发起人，避免跨用户碰撞。
    客户端不能传 key（见 schemas/ticket.py），因此无法构造他人的键去重放。
    """
    canonical = json.dumps(
        {
            "conversation_id": str(payload.conversation_id),
            "created_by": str(payload.created_by),
            "title": payload.title,
            "description": payload.description,
            "service_name": payload.service_name,
            "priority": payload.priority.value,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"ticket:{digest[:40]}"


def build_ticket_no(idempotency_key: str) -> str:
    """由幂等键确定性派生业务单号：ticket_no 只能是 idempotency_key 的纯函数。

    为什么绝对不能掺入 datetime.now() / 随机数（这里是真实踩过的坑）：
    幂等键是稳定的（同一业务操作永远得到同一个 key），单号若依赖"调用时刻"，
    跨天重放、崩溃恢复后的对账重建、日志归档后补录，都会算出不同的单号。
    同一业务事实出现两个编号时，uq_tickets_ticket_no 唯一约束非但帮不上忙，
    反而会让重建直接失败。而且这个缺陷会被"重放命中 _resolve_existing 快速路径"
    完全掩盖，只有在对账/补录路径才暴露。
    日期属于展示元数据，created_at 已经记录，不需要塞进单号。

    为什么取 12 位十六进制：去掉日期这个"分区"维度后，单号要在全局唯一，
    48 bit 比原来的 32 bit 更能抵抗碰撞；但真正的兜底仍是数据库唯一约束，
    不能把安全性建立在"哈希够长所以不会撞"这种概率假设上。
    """
    digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:12].upper()
    return f"INC-{digest}"


def is_idempotency_conflict(exc: IntegrityError) -> bool:
    """只把幂等键唯一约束冲突当作并发重放；其他约束错误必须原样暴露。

    asyncpg 抛出的 UniqueViolationError 带 constraint_name；
    SQLite 的 IntegrityError 只有消息文本，退化为按列名判断。
    """
    orig = exc.orig
    constraint = getattr(orig, "constraint_name", None)
    if constraint is not None:
        return str(constraint) == IDEMPOTENCY_CONSTRAINT
    return IDEMPOTENCY_CONSTRAINT in str(orig) or "idempotency_key" in str(orig)


class TicketService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._tickets = TicketRepository(session)
        self._logs = ToolExecutionLogRepository(session)
        self._conversations = ConversationRepository(session)
        self._users = UserRepository(session)

    async def create_ticket(
        self, payload: TicketCreate, *, idempotency_key: str | None = None
    ) -> Ticket:
        """创建工单。事务由请求级 Unit of Work 统一提交，本方法只 flush。

        idempotency_key 仅供测试覆盖用，公开 API 不接受该参数。
        """
        key = idempotency_key or build_idempotency_key(payload)

        # 1) 快速路径：已存在的操作直接回放结果，不再产生任何副作用
        existing = await self._logs.get_by_idempotency_key(key)
        if existing is not None:
            return await self._resolve_existing(existing, payload)

        await self._validate_references(payload)
        started = time.perf_counter()

        try:
            # 2) SAVEPOINT：唯一约束冲突只回滚这一段插入，
            #    不会连带丢弃同一请求里其他未提交的业务写入。
            async with self._session.begin_nested():
                log = await self._logs.create(
                    idempotency_key=key,
                    conversation_id=payload.conversation_id,
                    initiated_by=payload.created_by,
                    tool_name=TOOL_NAME,
                    tool_input=payload.model_dump(mode="json"),
                    status=ToolExecutionStatus.RUNNING.value,
                )
                ticket = await self._tickets.create(
                    ticket_no=build_ticket_no(key),
                    conversation_id=payload.conversation_id,
                    created_by=payload.created_by,
                    tool_execution_id=log.id,
                    title=payload.title,
                    description=payload.description,
                    service_name=payload.service_name,
                    priority=payload.priority.value,
                    status=TicketStatus.CREATING.value,
                )
        except IntegrityError as exc:
            # 3) 并发兜底：两个事务同时通过"先查再插"，唯一约束会拦下后到者。
            #    回滚后重新对账，绝不盲目重试创建。
            if not is_idempotency_conflict(exc):
                raise ExternalServiceError(
                    f"数据库约束冲突（非幂等冲突）：{type(exc.orig).__name__}"
                ) from exc
            winner = await self._logs.get_by_idempotency_key(key)
            if winner is None:
                raise ExternalServiceError("幂等键冲突但找不到既有执行记录，需人工对账") from exc
            return await self._resolve_existing(winner, payload)

        log.status = ToolExecutionStatus.SUCCEEDED.value
        log.attempts = 1
        log.latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        log.tool_output = {"ticket_id": str(ticket.id), "ticket_no": ticket.ticket_no}
        ticket.status = TicketStatus.CREATED.value
        await self._session.flush()
        return ticket

    async def _resolve_existing(self, log: ToolExecutionLog, payload: TicketCreate) -> Ticket:
        # 归属校验：即使幂等键泄露，也不能用它读取/劫持他人的执行结果。
        # 阶段 6 接入认证后，这里的 created_by 应改为可信认证主体。
        if log.initiated_by != payload.created_by or log.conversation_id != payload.conversation_id:
            raise PermissionDeniedError("该幂等键不属于当前用户或会话")

        status = ToolExecutionStatus(log.status)
        if status is ToolExecutionStatus.SUCCEEDED:
            ticket = await self._tickets.get_by_tool_execution_id(log.id)
            if ticket is None:
                # 明确报错而不是重新创建：远端可能已成功，重建会造成重复副作用
                raise ExternalServiceError(f"执行记录 {log.id} 已成功但未关联工单，需人工对账")
            return ticket
        if status in (ToolExecutionStatus.PENDING, ToolExecutionStatus.RUNNING):
            raise ConflictError(f"同一操作 {log.idempotency_key} 正在执行中，请稍后查询结果")
        raise ConflictError(f"同一操作 {log.idempotency_key} 此前执行失败，需使用新幂等键显式重试")

    async def _validate_references(self, payload: TicketCreate) -> None:
        if await self._users.get(payload.created_by) is None:
            raise NotFoundError(f"用户 {payload.created_by} 不存在")
        conversation = await self._conversations.get(payload.conversation_id)
        if conversation is None:
            raise NotFoundError(f"会话 {payload.conversation_id} 不存在")
        if conversation.user_id != payload.created_by:
            raise PermissionDeniedError("会话不属于当前用户")

    async def get_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self._tickets.get(ticket_id)
        if ticket is None:
            raise NotFoundError(f"工单 {ticket_id} 不存在")
        return ticket

    async def list_tickets(self, conversation_id: uuid.UUID) -> Sequence[Ticket]:
        return await self._tickets.list_by_conversation(conversation_id)

    async def list_execution_logs(self, conversation_id: uuid.UUID) -> Sequence[ToolExecutionLog]:
        return await self._logs.list_by_conversation(conversation_id)

    async def count_tickets(self, conversation_id: uuid.UUID) -> int:
        return await self._tickets.count_by_conversation(conversation_id)

    def describe_log(self, log: ToolExecutionLog) -> dict[str, Any]:
        """为阶段 7 的历史查询准备结构化摘要，避免把 ORM 对象泄漏给 API 层。"""
        return {
            "id": str(log.id),
            "tool_name": log.tool_name,
            "status": log.status,
            "error_type": log.error_type,
            "tool_output": log.tool_output,
        }
