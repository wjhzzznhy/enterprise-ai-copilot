"""use JSONB on PostgreSQL and add composite indexes

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-07

执行记录表是阶段 7 历史查询的事实来源：
- JSONB 支持 GIN 索引与高效键值查询（模型用 with_variant 保持 SQLite 兼容）；
- (conversation_id, created_at) 复合索引覆盖"按会话倒序取历史"的查询。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.alter_column(
        "tool_execution_logs",
        "tool_input",
        existing_type=sa.JSON(),
        type_=_JSONB,
        existing_nullable=False,
        postgresql_using="tool_input::jsonb",
    )
    op.alter_column(
        "tool_execution_logs",
        "tool_output",
        existing_type=sa.JSON(),
        type_=_JSONB,
        existing_nullable=True,
        postgresql_using="tool_output::jsonb",
    )
    op.create_index(
        "ix_tool_execution_logs_conversation_created",
        "tool_execution_logs",
        ["conversation_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_conversation_created",
        "tickets",
        ["conversation_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tickets_conversation_created", table_name="tickets")
    op.drop_index("ix_tool_execution_logs_conversation_created", table_name="tool_execution_logs")
    op.alter_column(
        "tool_execution_logs",
        "tool_output",
        existing_type=_JSONB,
        type_=sa.JSON(),
        existing_nullable=True,
        postgresql_using="tool_output::json",
    )
    op.alter_column(
        "tool_execution_logs",
        "tool_input",
        existing_type=_JSONB,
        type_=sa.JSON(),
        existing_nullable=False,
        postgresql_using="tool_input::json",
    )
