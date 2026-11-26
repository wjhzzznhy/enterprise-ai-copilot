import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import ToolExecutionStatus
from app.models.mixins import TimestampMixin
from app.models.types import JsonObject


class ToolExecutionLog(TimestampMixin, Base):
    """一次有副作用的工具执行记录（审计 + 幂等的锚点）。

    设计要点：
    - idempotency_key 唯一，是"同一业务操作"的判重依据，并发安全由数据库唯一约束保证；
    - 工单状态不塞进 tickets：tickets 只描述业务结果，本表描述执行过程与重试状态；
    - tool_input / tool_output 用结构化 JSON(B) 保存摘要，避免拼接文本导致无法核验；
    - 阶段 6 会在此表基础上加审批人、错误分类与对账状态。
    """

    __tablename__ = "tool_execution_logs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_tool_execution_logs_idempotency_key"),
        # 历史查询按会话 + 时间倒序，复合索引避免排序
        Index("ix_tool_execution_logs_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    initiated_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_input: Mapped[dict[str, Any]] = mapped_column(JsonObject, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ToolExecutionStatus.PENDING.value
    )
    tool_output: Mapped[dict[str, Any] | None] = mapped_column(JsonObject, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # 0005 起补齐"一次执行"的可观测维度：
    # request_id / trace_id 把执行记录关联到一次 HTTP 请求与未来 Langfuse Trace；
    # started_at / finished_at 记录真实执行窗口（created_at 只是记录创建时间）；
    # retryable / error_message 支撑 W4 的错误分类与崩溃对账，不能塞进 tickets。
    # retryable 用 server_default 以便给已有数据加非空列，模型与迁移必须一致。
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retryable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
