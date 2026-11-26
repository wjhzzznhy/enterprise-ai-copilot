"""W3 垂直切片的 API 测试。

用 AsyncClient + ASGITransport 而不是同步 TestClient：
- 依赖覆盖里复用同一个 AsyncSession，保持与测试 fixture 同一事件循环；
- 可以真实走一遍 middleware → 依赖注入 → Agent → Service → Repository → 响应模型。

依赖覆盖只替换 Session 来源，不替换 Service / Agent，因此测的是完整调用链。
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.main import app
from app.models import Conversation, User
from app.repositories.user import UserRepository
from app.schemas.conversation import ConversationCreate
from app.services.conversation import ConversationService, derive_thread_id


@pytest.fixture
async def api_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
async def seeded(db_session: AsyncSession) -> tuple[User, Conversation]:
    user = await UserRepository(db_session).create(username="alice", display_name="Alice")
    conversation = await ConversationService(db_session).create(
        ConversationCreate(user_id=user.id, title="Redis 故障")
    )
    await db_session.commit()
    return user, conversation


async def test_chat_routes_knowledge_and_returns_request_id(
    api_client: AsyncClient, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    resp = await api_client.post(
        "/api/v1/chat",
        json={
            "conversation_id": str(conversation.id),
            "user_id": str(user.id),
            "message": "Redis 经常连接超时，应该怎么排查？",
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["intent"] == "knowledge"
    assert body["thread_id"] == derive_thread_id(conversation.id)
    assert body["request_id"] == resp.headers["X-Request-ID"]
    assert body["tool_result"] is None


async def test_chat_operation_creates_ticket_and_history_api_can_read_it(
    api_client: AsyncClient, seeded: tuple[User, Conversation]
) -> None:
    user, conversation = seeded
    payload = {
        "conversation_id": str(conversation.id),
        "user_id": str(user.id),
        "message": "Redis 连接超时，创建故障工单",
        "operation": {
            "title": "Redis 连接超时",
            "service_name": "redis",
            "priority": "high",
        },
    }

    first = await api_client.post("/api/v1/chat", json=payload)
    second = await api_client.post("/api/v1/chat", json=payload)
    assert first.status_code == second.status_code == 200
    ticket_no = first.json()["tool_result"]["ticket_no"]
    assert ticket_no.startswith("INC-")
    # 重复请求回放同一张工单，不产生第二次副作用
    assert second.json()["tool_result"]["ticket_no"] == ticket_no

    tickets = await api_client.get(f"/api/v1/conversations/{conversation.id}/tickets")
    executions = await api_client.get(f"/api/v1/conversations/{conversation.id}/executions")
    assert tickets.status_code == executions.status_code == 200
    assert len(tickets.json()) == 1
    assert len(executions.json()) == 1
    assert executions.json()[0]["tool_output"]["ticket_no"] == ticket_no


async def test_create_conversation_persists_thread_id(
    api_client: AsyncClient, seeded: tuple[User, Conversation]
) -> None:
    user, _ = seeded
    resp = await api_client.post(
        "/api/v1/conversations", json={"user_id": str(user.id), "title": "新会话"}
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["thread_id"] == derive_thread_id(uuid.UUID(body["id"]))


async def test_create_ticket_unknown_user_uses_unified_error_shape(
    api_client: AsyncClient, seeded: tuple[User, Conversation]
) -> None:
    _, conversation = seeded
    resp = await api_client.post(
        "/api/v1/tickets",
        json={
            "conversation_id": str(conversation.id),
            "created_by": str(uuid.uuid4()),
            "title": "不存在用户",
            "service_name": "redis",
        },
    )
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "not_found"
    assert resp.headers["X-Request-ID"] == body["request_id"]
