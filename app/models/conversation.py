import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import TimestampMixin


class Conversation(TimestampMixin, Base):
    """业务会话（业务事实，不是工作流状态）。

    与 LangGraph 的 thread_id 是两回事：
    thread_id 属于工作流引擎的检查点，本表属于业务事实。

    【决策 D1，2026-11-12 定稿】"两回事"不等于"互不相关"，两者采用 1:1 稳定映射：
    - thread_id 由 conversation_id 经 UUIDv5 派生（见
      app.services.conversation.derive_thread_id），是纯函数，进程重启、
      崩溃恢复后仍能重算，阶段 6 审批暂停/恢复才有可靠锚点；
    - 阶段 3 把派生值落成 conversations.thread_id 唯一列（0005 迁移），
      让它可查询、可审计；在此之前本表不加列、不建表、不产生新迁移；
    - 不把 Checkpoint 数据或 thread 运行状态写进本表：LangGraph Checkpointer
      独立管理（指引阶段 2 明确要求业务数据 / Checkpoint / 观测数据不混表）。
    代价：一个会话只能有一条工作流线程。若将来要支持并行线程或"重开工作流"，
    需改为 conversation_threads 映射表并做数据迁移，不能原地复用一个字段。
    """

    __tablename__ = "conversations"
    # 显式命名唯一约束：Alembic autogenerate / alembic check 依赖稳定名称比对，
    # 用 mapped_column(unique=True) 会生成随机名，导致每次 check 都误报漂移。
    __table_args__ = (UniqueConstraint("thread_id", name="uq_conversations_thread_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False, default="新会话")
    # W2 之前的历史会话没有 thread_id，故 nullable=True；唯一约束保证一条业务会话
    # 只对应一条工作流线程（决策 D1）。列里存的是派生值，不存 Checkpoint 内容。
    thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
