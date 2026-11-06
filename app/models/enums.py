from enum import StrEnum


class UserRole(StrEnum):
    EMPLOYEE = "employee"
    IT_SUPPORT = "it_support"
    ADMIN = "admin"


class TicketPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketStatus(StrEnum):
    """工单状态。

    PENDING_APPROVAL / APPROVED / REJECTED 留给阶段 6 的 HITL 审批流程；
    阶段 2 的业务服务直接创建工单，只使用 CREATING / CREATED / FAILED。
    """

    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    CREATING = "creating"
    CREATED = "created"
    FAILED = "failed"


class ToolExecutionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    INDEXED = "indexed"
    FAILED = "failed"
