import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import Conversation
from app.repositories.conversation import ConversationRepository
from app.repositories.user import UserRepository
from app.schemas.conversation import ConversationCreate

# 固定命名空间：UUIDv5 的输入之一，一经发布不可修改。
# 改了它，所有历史 conversation 派生出的 thread_id 都会变化，
# 阶段 3/6 已写入的 Checkpoint 会全部失联。这是"稳定标识符"的典型约束。
THREAD_NAMESPACE = uuid.UUID("7a4c1e90-2b6d-4c83-9f15-6d0e3b8a1f42")


def derive_thread_id(conversation_id: uuid.UUID) -> str:
    """由业务会话 ID 稳定派生 LangGraph thread_id（决策 D1 的可执行部分）。

    为什么不直接拿 conversation_id 当 thread_id：
    指引阶段 0 要求 conversation_id / thread_id / request_id 三者分离；
    两个 ID 取值相同会让"这是业务事实还是工作流线程"在日志和 Trace 里无法区分，
    将来想给一个会话开多条线程也会撞车。

    为什么用 UUIDv5 而不是 uuid4：
    Checkpointer 靠 thread_id 找回暂停的图；随机值一旦没落库就永久丢失，
    审批中的工单再也恢复不了。UUIDv5 是纯函数，任何时候都能由 conversation_id 重算。
    阶段 3 落库只是让它"可查询/可审计"，不是让它"存在"。

    注意：本函数只定义标识符契约，不写库、不建表、不引入 Checkpointer；
    它也不替代 request_id（请求级追踪，见 core/request_context.py）。
    """
    return str(uuid.uuid5(THREAD_NAMESPACE, str(conversation_id)))


class ConversationService:
    """业务会话服务。

    不依赖 FastAPI Request / Response，可在 API、Agent 节点、测试中复用。
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._conversations = ConversationRepository(session)
        self._users = UserRepository(session)

    async def create(self, payload: ConversationCreate) -> Conversation:
        user = await self._users.get(payload.user_id)
        if user is None:
            raise NotFoundError(f"用户 {payload.user_id} 不存在")
        # UUIDv5 映射要求 id 在创建前就确定：先生成 id，再派生 thread_id，
        # 一次 flush 写入两者，避免出现"有会话但无线程映射"的中间态。
        conversation_id = uuid.uuid4()
        conversation = await self._conversations.create(
            user_id=payload.user_id,
            title=payload.title,
            conversation_id=conversation_id,
            thread_id=derive_thread_id(conversation_id),
        )
        # 事务由请求级 Unit of Work 统一提交；Service 只 flush
        await self._session.flush()
        return conversation

    async def get(self, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"会话 {conversation_id} 不存在")
        return conversation

    async def list_by_user(self, user_id: uuid.UUID, limit: int = 20) -> Sequence[Conversation]:
        return await self._conversations.list_by_user(user_id, limit=limit)
