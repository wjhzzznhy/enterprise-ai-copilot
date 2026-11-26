import uuid

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import TicketPriority, TicketStatus
from app.models.mixins import TimestampMixin


class Ticket(TimestampMixin, Base):
    """故障工单（业务事实）。

    tool_execution_id 唯一：一次工具执行最多产出一张工单。
    这样重复提交命中幂等键时，能从执行记录直接找回既有工单，
    而不需要靠标题或服务名模糊匹配。
    """

    __tablename__ = "tickets"
    __table_args__ = (
        UniqueConstraint("ticket_no", name="uq_tickets_ticket_no"),
        UniqueConstraint("tool_execution_id", name="uq_tickets_tool_execution_id"),
        Index("ix_tickets_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    ticket_no: Mapped[str] = mapped_column(String(32), nullable=False)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    tool_execution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tool_execution_logs.id", ondelete="RESTRICT"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    service_name: Mapped[str] = mapped_column(String(128), nullable=False)
    priority: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TicketPriority.MEDIUM.value
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TicketStatus.CREATING.value
    )
    # W5 起工单可能来自外部系统（MCP Server 背后的业务系统）：
    # external_system + external_ticket_id 记录远端身份，ticket_no 仍是本地主键业务号。
    # 本阶段先落列不写值，避免接入 MCP 时再改表结构。
    external_system: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_ticket_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
