import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Ticket


class TicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, ticket_id: uuid.UUID) -> Ticket | None:
        return await self._session.get(Ticket, ticket_id)

    async def get_by_no(self, ticket_no: str) -> Ticket | None:
        result = await self._session.execute(select(Ticket).where(Ticket.ticket_no == ticket_no))
        return result.scalar_one_or_none()

    async def get_by_tool_execution_id(self, log_id: uuid.UUID) -> Ticket | None:
        result = await self._session.execute(
            select(Ticket).where(Ticket.tool_execution_id == log_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        ticket_no: str,
        conversation_id: uuid.UUID,
        created_by: uuid.UUID,
        tool_execution_id: uuid.UUID,
        title: str,
        description: str,
        service_name: str,
        priority: str,
        status: str,
    ) -> Ticket:
        entity = Ticket(
            ticket_no=ticket_no,
            conversation_id=conversation_id,
            created_by=created_by,
            tool_execution_id=tool_execution_id,
            title=title,
            description=description,
            service_name=service_name,
            priority=priority,
            status=status,
        )
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def list_by_conversation(
        self, conversation_id: uuid.UUID, limit: int = 50
    ) -> Sequence[Ticket]:
        result = await self._session.execute(
            select(Ticket)
            .where(Ticket.conversation_id == conversation_id)
            .order_by(Ticket.created_at.desc())
            .limit(limit)
        )
        return result.scalars().all()

    async def count_by_conversation(self, conversation_id: uuid.UUID) -> int:
        """用 SQL 聚合计数，不受列表查询 limit 影响。"""
        result = await self._session.execute(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.conversation_id == conversation_id)
        )
        return int(result.scalar_one())
