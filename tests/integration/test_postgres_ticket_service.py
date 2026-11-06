"""真实 PostgreSQL 集成测试（可选，默认跳过）。

CI / 无 Docker 环境不依赖它；本地验证时提供 COPILOT_TEST_DATABASE_URL，
URL 在 fixture 运行时才读取（不是模块导入期），且目标库名必须形如
`copilot_test` / `test_copilot`，避免对开发库执行 drop_all：

    docker exec copilot-postgres psql -U copilot -d postgres -c "CREATE DATABASE copilot_test"
    $env:COPILOT_TEST_DATABASE_URL = "postgresql+asyncpg://copilot:copilot@127.0.0.1:15433/copilot_test"
    uv run pytest -m integration -q
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base
from app.repositories.conversation import ConversationRepository
from app.repositories.user import UserRepository
from app.schemas.ticket import TicketCreate
from app.services.ticket import TicketService

pytestmark = pytest.mark.integration


def _resolve_test_database_url() -> str:
    """运行时解析并强校验，防止误连开发库后 drop_all。"""
    url = os.getenv("COPILOT_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("未提供 COPILOT_TEST_DATABASE_URL")
    database = make_url(url).database or ""
    if not (database.endswith("_test") or database.startswith("test_")):
        pytest.skip(f"目标库 {database!r} 不是一次性测试库，拒绝执行析构性测试")
    return url


@pytest.fixture
async def pg_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(_resolve_test_database_url())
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
    conv = await ConversationRepository(pg_session).create(user_id=user.id, title="Redis 故障")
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
    # 显式提交，验证数据真的落库（而不是只存在于 session 身份映射里）
    await pg_session.commit()

    assert first.id == second.id
    assert await service.count_tickets(conv.id) == 1
    logs = await service.list_execution_logs(conv.id)
    assert len(logs) == 1
    assert logs[0].tool_output is not None
    assert logs[0].tool_output["ticket_id"] == str(first.id)


async def test_jsonb_columns_on_postgres(pg_session: AsyncSession):
    result = await pg_session.execute(
        text(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = 'tool_execution_logs' AND column_name = 'tool_input'"
        )
    )
    assert result.scalar_one() == "jsonb"


async def test_real_concurrent_duplicate_requests_create_only_one_ticket(
    pg_session: AsyncSession,
):
    """两个独立连接/事务同时提交同一操作：数据库唯一约束必须兜底。

    这是 README 里"并发安全"的实测证据，而不是单连接上的模拟。
    """
    url = _resolve_test_database_url()
    user = await UserRepository(pg_session).create(username="alice", display_name="Alice")
    conv = await ConversationRepository(pg_session).create(user_id=user.id, title="并发测试")
    await pg_session.commit()
    payload = TicketCreate(
        conversation_id=conv.id,
        created_by=user.id,
        title="Redis 连接超时",
        service_name="redis",
    )
    barrier = asyncio.Barrier(2)

    async def worker() -> uuid.UUID:
        engine = create_async_engine(url)
        try:
            async with async_sessionmaker(engine, expire_on_commit=False)() as session:
                await barrier.wait()
                ticket = await TicketService(session).create_ticket(payload)
                await session.commit()
                return ticket.id
        finally:
            await engine.dispose()

    ticket_ids = await asyncio.gather(worker(), worker())

    assert ticket_ids[0] == ticket_ids[1]
    assert await TicketService(pg_session).count_tickets(conv.id) == 1
