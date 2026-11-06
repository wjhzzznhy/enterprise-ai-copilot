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
    engine = get_engine()
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：请求级 Session，用完即关。

    事务边界设计（面试考点）：
    - Session 的生命周期与请求绑定，由依赖注入统一管理，
      业务代码（Service/Repository）不自己创建 Session，保证可测试性。
    - 请求处理抛异常时显式 rollback 再重新抛出：
      虽然连接归还连接池时未提交事务也会被丢弃，但显式回滚让意图明确，
      并避免依赖"隐式清理"这类容易被版本变更破坏的行为。
    """
    async with get_session_factory()() as session:
        try:
            yield session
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
