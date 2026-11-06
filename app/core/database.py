import asyncio
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_url,
            echo=settings.db_echo,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
            # 服务端语句超时，避免单个慢查询长期占用连接
            connect_args={
                "server_settings": {"statement_timeout": str(settings.db_statement_timeout_ms)}
            },
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(),
            expire_on_commit=False,
        )
    return _session_factory


async def ping_database() -> None:
    """对数据库执行一次 SELECT 1，验证连接可用性。

    约定：可达则正常返回；不可达（连接失败、超时等）抛出异常，
    由调用方决定如何降级（如 readiness 接口返回 503）。
    刻意不在这里吞异常——健康检查的失败必须向上暴露，不能被静默。
    """

    async def _ping() -> None:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    # readiness 是负载均衡依据，必须自身有上界，不能被挂起的数据库拖死
    await asyncio.wait_for(_ping(), timeout=get_settings().readiness_timeout_seconds)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：请求级 Unit of Work。

    事务边界只有一处：请求成功 → 统一 commit；任何异常 → 统一 rollback。
    Service 只 flush，不自己 commit，避免同一请求内多次提交导致部分写入，
    也避免 Service 自行 rollback 时连带丢弃同请求的其他未提交操作。
    """
    async with get_session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """应用关闭时释放连接池。"""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
