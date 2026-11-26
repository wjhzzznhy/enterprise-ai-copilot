"""最小工作流图测试：五分支路由、Checkpoint 恢复、State 可序列化。

使用内存 SQLite + 真实 Service（不 mock 业务层）：
这样测试同时验证"节点 → Service → Repository"的调用链没有断层。
"""

import json
import uuid

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import build_graph
from app.agent.runner import AgentRunner
from app.agent.state import AgentState
from app.core.exceptions import NotFoundError
from app.models import Conversation, User
from app.repositories.user import UserRepository
from app.schemas.conversation import ConversationCreate
from app.services.conversation import ConversationService, derive_thread_id
from app.services.ticket import TicketService


@pytest.fixture
async def seeded(db_session: AsyncSession) -> tuple[User, Conversation]:
    user = await UserRepository(db_session).create(username="alice", display_name="Alice")
    conversation = await ConversationService(db_session).create(
        ConversationCreate(user_id=user.id, title="Redis 故障")
    )
    await db_session.commit()
    return user, conversation


def make_runner(session: AsyncSession) -> AgentRunner:
    """每个用例独立 Checkpointer，避免测试间线程状态串味。"""
    return AgentRunner(graph=build_graph(InMemorySaver()))


def make_state(
    conversation: Conversation, user_id: uuid.UUID, message: str, plan: dict | None = None
) -> AgentState:
    return {
        "conversation_id": str(conversation.id),
        "thread_id": derive_thread_id(conversation.id),
        "request_id": "req_graph_test",
        "user_id": str(user_id),
        "user_input": message,
        "operation_plan": plan,
    }


async def test_knowledge_branch_returns_placeholder(
    db_session: AsyncSession, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    result = await make_runner(db_session).invoke(
        make_state(conversation, user.id, "Redis 经常连接超时，应该怎么排查？"),
        ticket_service=TicketService(db_session),
    )

    assert result["intent"] == "knowledge"
    assert "知识库尚未建立索引" in result["answer"]
    # State 必须能整体 JSON 序列化，否则 Checkpointer 会在恢复时失败
    assert json.loads(json.dumps(result))["conversation_id"] == str(conversation.id)


@pytest.mark.parametrize(
    ("message", "expected_intent", "fragment"),
    [
        ("查询 Redis 当前服务状态", "status", "MCP"),
        ("根据故障文档和当前服务状态生成分析报告", "analysis", "尚未接入"),
    ],
)
async def test_readonly_branches(
    db_session: AsyncSession,
    seeded: tuple[User, Conversation],
    message: str,
    expected_intent: str,
    fragment: str,
) -> None:
    user, conversation = seeded
    result = await make_runner(db_session).invoke(
        make_state(conversation, user.id, message), ticket_service=TicketService(db_session)
    )
    assert result["intent"] == expected_intent
    assert fragment in result["answer"]


async def test_operation_branch_creates_ticket_once(
    db_session: AsyncSession, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    plan = {"title": "Redis 连接超时", "service_name": "redis", "priority": "high"}
    runner = make_runner(db_session)
    service = TicketService(db_session)

    first = await runner.invoke(
        make_state(conversation, user.id, "创建故障工单", plan), ticket_service=service
    )
    second = await runner.invoke(
        make_state(conversation, user.id, "创建故障工单", plan), ticket_service=service
    )

    assert first["tool_result"] is not None
    assert second["tool_result"] is not None
    assert first["tool_result"]["ticket_no"].startswith("INC-")
    # 同一 thread_id 重复提交：幂等键在 Service 层派生，第二次回放同一张工单
    assert second["tool_result"]["ticket_no"] == first["tool_result"]["ticket_no"]
    assert await service.count_tickets(conversation.id) == 1


async def test_missing_plan_does_not_create_ticket(
    db_session: AsyncSession, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    service = TicketService(db_session)
    result = await make_runner(db_session).invoke(
        make_state(conversation, user.id, "创建故障工单"), ticket_service=service
    )

    assert result["error"] == "missing_operation_plan"
    assert result["tool_result"] is None
    assert await service.count_tickets(conversation.id) == 0


async def test_history_branch_reads_execution_logs(
    db_session: AsyncSession, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    service = TicketService(db_session)
    runner = make_runner(db_session)
    plan = {"title": "Redis 连接超时", "service_name": "redis"}
    created = await runner.invoke(
        make_state(conversation, user.id, "创建故障工单", plan), ticket_service=service
    )

    history = await runner.invoke(
        make_state(conversation, user.id, "上次创建工单为什么失败？"), ticket_service=service
    )

    assert history["intent"] == "history"
    assert history["tool_result"] is not None
    assert created["tool_result"] is not None
    executions = history["tool_result"]["executions"]
    assert len(executions) == 1
    assert executions[0]["status"] == "succeeded"
    assert executions[0]["tool_output"]["ticket_no"] == created["tool_result"]["ticket_no"]


async def test_checkpointer_keeps_thread_state_and_isolates_threads(
    db_session: AsyncSession, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    thread_id = derive_thread_id(conversation.id)
    saver = InMemorySaver()
    runner = AgentRunner(graph=build_graph(saver))
    service = TicketService(db_session)

    await runner.invoke(
        make_state(conversation, user.id, "Redis 怎么排查？"), ticket_service=service
    )
    snapshot = await runner.snapshot(thread_id)
    assert snapshot is not None
    assert snapshot.values["intent"] == "knowledge"
    assert snapshot.values["user_input"] == "Redis 怎么排查？"

    # 相同 thread_id 再调用：新输入覆盖 user_input，但 conversation_id 等通道仍保留
    await runner.invoke(
        {
            "thread_id": thread_id,
            "user_input": "查询服务状态",
            "operation_plan": None,
        },
        ticket_service=service,
    )
    snapshot = await runner.snapshot(thread_id)
    assert snapshot is not None
    assert snapshot.values["conversation_id"] == str(conversation.id)
    assert snapshot.values["intent"] == "status"

    other_thread = derive_thread_id(uuid.uuid4())
    # LangGraph 1.2 对未创建过的 thread 返回 values={} 的空快照，而不是 None
    other_snapshot = await runner.snapshot(other_thread)
    assert other_snapshot is not None
    assert other_snapshot.values == {}


async def test_node_error_propagates_as_app_error(
    db_session: AsyncSession, seeded: tuple[User, Conversation]
) -> None:
    """节点抛出的业务异常必须原样上浮，由 API 统一异常处理器转成固定错误码。"""
    _, conversation = seeded
    unknown_user = uuid.uuid4()
    with pytest.raises(NotFoundError):
        await make_runner(db_session).invoke(
            make_state(
                conversation,
                unknown_user,
                "创建故障工单",
                {"title": "错误用户", "service_name": "redis"},
            ),
            ticket_service=TicketService(db_session),
        )
