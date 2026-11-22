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
    """工单状态：只描述"工具执行之后"的业务事实。

    【决策 D2，2026-11-12 定稿】审批状态已从本枚举移除，改由 ApprovalStatus 表达：
    - 审批发生在工具执行之前，阶段 6 的拒绝路径根本不会创建工单；把
      pending_approval 放进工单状态，等于要求先存在一张"尚未存在的工单"；
    - 工单状态与执行状态双写时，必须明确 source of truth：
      过程/重试/对账以 tool_execution_logs.status 为准，本枚举只是业务投影。
    """

    CREATING = "creating"
    CREATED = "created"
    FAILED = "failed"


class ApprovalStatus(StrEnum):
    """人工审批状态（决策 D2 的契约定义，阶段 6 才落库）。

    当前只是 Python 侧枚举，不产生任何数据库列或迁移。现在定义它，是为了把
    "审批 ≠ 工单状态"固定下来，避免阶段 3~5 有人图省事把审批态写回 tickets.status。

    阶段 6 的 approval_requests 表计划字段（拒绝路径也必须落一条记录，
    否则指引要求的"拒绝原因审计"无处可查）：
    conversation_id / tool_execution_id / requested_by / plan(JSONB) /
    status / decided_by / decided_at / reason / expires_at。
    EXPIRED 表示审批超时未处理，超时绝不能默认视为批准。
    """

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ToolExecutionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    INDEXED = "indexed"
    FAILED = "failed"
