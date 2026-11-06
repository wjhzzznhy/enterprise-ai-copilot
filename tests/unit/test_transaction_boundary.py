"""请求级 Unit of Work：提交/回滚只能由依赖注入发生一次。"""

from collections.abc import AsyncGenerator
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core import database as app_database
from app.models import Base
from app.repositories.user import UserRepository


@pytest.fixture
def sqlite_factory(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    monkeypatch.setattr(app_database, "get_session_factory", lambda: async_sessionmaker(engine))
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def test_dependency_commits_on_success(sqlite_factory):
    engine, factory = sqlite_factory
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # get_db_session 是 async generator；标注为 Iterator 时 mypy 看不到 athrow
    gen = cast(AsyncGenerator[AsyncSession], app_database.get_db_session())
    session = await gen.__anext__()
    user = await UserRepository(session).create(username="alice", display_name="Alice")
    user_id = user.id
    with pytest.raises(StopAsyncIteration):
        await gen.__anext__()

    # 用全新的 session 验证数据真的被提交
    async with factory() as other:
        assert await UserRepository(other).get(user_id) is not None
    await engine.dispose()


async def test_dependency_rolls_back_on_exception(sqlite_factory):
    engine, factory = sqlite_factory
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # get_db_session 是 async generator；标注为 Iterator 时 mypy 看不到 athrow
    gen = cast(AsyncGenerator[AsyncSession], app_database.get_db_session())
    session = await gen.__anext__()
    user = await UserRepository(session).create(username="alice", display_name="Alice")
    user_id = user.id
    with pytest.raises(ValueError):
        await gen.athrow(ValueError("boom"))

    async with factory() as other:
        assert await UserRepository(other).get(user_id) is None
    await engine.dispose()
