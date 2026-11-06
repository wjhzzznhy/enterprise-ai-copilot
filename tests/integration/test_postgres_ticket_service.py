"""真实 PostgreSQL 集成测试（可选，默认跳过）。

CI / 无 Docker 环境不依赖它；本地验证时提供 COPILOT_TEST_DATABASE_URL，
且 URL 必须指向一次性测试库（库名含 test），避免误删开发数据：

    docker exec copilot-postgres psql -U copilot -d postgres -c "CREATE DATABASE copilot_test"
    $env:COPILOT_TEST_DATABASE_URL = "postgresql+asyncpg://copilot:copilot@127.0.0.1:15433/copilot_test"
    uv run pytest tests/integration -q
"""

import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base
from app.repositories.conversation import ConversationRepository
from app.repositories.user import UserRepository
from app.schemas.ticket import TicketCreate
from app.services.ticket import TicketService

URL = os.getenv("COPILOT_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not URL or "test" not in URL,
    reason="需要显式提供一次性测试库 COPILOT_TEST_DATABASE_URL",
)


@pytest.fixture
async def pg_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(URL)
    async with engine.begin() as conn:
        # PostgreSQL 的 extension 是按数据库安装的：迁移 0002 装在 copilot 库，
        # 新建的测试库不会自动继承，bootstrap 时必须显式建一次。
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def test_pgvector_extension_installed(pg_session: AsyncSession):
    result = await pg_session.execute(
        text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
    )
    assert result.scalar_one_or_none() == "vector"


async def test_ticket_idempotency_on_postgres(pg_session: AsyncSession):
    user = await UserRepository(pg_session).create(username="alice", display_name="Alice")
    conv = await ConversationRepository(pg_session).create(
        user_id=user.id, title="Redis 故障"
    )
    await pg_session.commit()

    service = TicketService(pg_session)
    payload = TicketCreate(
        conversation_id=conv.id,
        created_by=user.id,
        title="Redis 连接超时",
        description="连接池打满",
        service_name="redis",
    )
    first = await service.create_ticket(payload)
    second = await service.create_ticket(payload)

    assert first.id == second.id
    assert await service.count_tickets(conv.id) == 1
    logs = await service.list_execution_logs(conv.id)
    assert len(logs) == 1
    assert logs[0].tool_output is not None
    assert logs[0].tool_output["ticket_id"] == str(first.id)
