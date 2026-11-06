"""测试用内存 SQLite 数据库。

为什么不用真实 PostgreSQL 跑 Repository/Service 单测：
- 单测必须能在没有 Docker 的环境（含 CI）里跑；
- 业务模型刻意只用跨库可移植类型（Uuid/String/JSON/DateTime），
  所以 SQLite 能覆盖 CRUD、唯一约束与事务回滚路径；
- PostgreSQL 特有的 pgvector、并发事务行为留到 integration 测试验证。
"""

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.models import Base


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    # SQLite 默认关闭外键约束，不开就等于完全没测到 FK / ondelete 行为
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session

    await engine.dispose()
