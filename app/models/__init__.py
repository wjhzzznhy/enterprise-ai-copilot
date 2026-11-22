"""ORM 模型汇总导出。

Alembic 的 env.py 只 import 本模块的 Base，因此所有模型必须在这里登记，
否则 autogenerate / alembic check 会认为表不存在。
"""

from app.models.base import Base
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.enums import (
    ApprovalStatus,
    DocumentStatus,
    TicketPriority,
    TicketStatus,
    ToolExecutionStatus,
    UserRole,
)
from app.models.ticket import Ticket
from app.models.tool_execution_log import ToolExecutionLog
from app.models.user import User

__all__ = [
    "ApprovalStatus",
    "Base",
    "Conversation",
    "Document",
    "DocumentStatus",
    "Ticket",
    "TicketPriority",
    "TicketStatus",
    "ToolExecutionLog",
    "ToolExecutionStatus",
    "User",
    "UserRole",
]
