"""阶段 3（W3）：落地工作流关联列与执行观测列

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-26

决策依据（README「数据模型演进契约」D1）：
- conversations.thread_id 是 UUIDv5 派生值的持久化投影，便于审计与查询；
  唯一约束把"一个会话一条工作流线程"固化到数据库层。
- tool_execution_logs 补 request_id / trace_id / started_at / finished_at /
  retryable / error_message，让一次执行可关联请求、可分类错误、可对账。
- tickets 补 external_system / external_ticket_id，为 W5 MCP 远端工单预留身份映射。

全部新增列对历史数据兼容（可空，或使用 server_default），因此升级不需要回填脚本。
Checkpoint 与 Trace 数据不进业务表，仍由 LangGraph / Langfuse 各自管理。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("thread_id", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_conversations_thread_id", "conversations", ["thread_id"])

    op.add_column(
        "tool_execution_logs", sa.Column("request_id", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "tool_execution_logs", sa.Column("trace_id", sa.String(length=128), nullable=True)
    )
    op.add_column(
        "tool_execution_logs", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "tool_execution_logs", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "tool_execution_logs",
        sa.Column("retryable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("tool_execution_logs", sa.Column("error_message", sa.Text(), nullable=True))

    op.add_column("tickets", sa.Column("external_system", sa.String(length=64), nullable=True))
    op.add_column("tickets", sa.Column("external_ticket_id", sa.String(length=128), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "external_ticket_id")
    op.drop_column("tickets", "external_system")

    op.drop_column("tool_execution_logs", "error_message")
    op.drop_column("tool_execution_logs", "retryable")
    op.drop_column("tool_execution_logs", "finished_at")
    op.drop_column("tool_execution_logs", "started_at")
    op.drop_column("tool_execution_logs", "trace_id")
    op.drop_column("tool_execution_logs", "request_id")

    op.drop_constraint("uq_conversations_thread_id", "conversations", type_="unique")
    op.drop_column("conversations", "thread_id")
