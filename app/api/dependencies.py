"""FastAPI 依赖装配层。

request_id 与事务边界由 core.database.get_db_session 提供；
这里只负责"把同一个 Session 包装成不同 Service"。
FastAPI 默认按依赖函数缓存，同一次请求内两个 Service 拿到的是同一个 Session，
因此一次聊天请求里分类、建单、读历史处在同一事务，不会各自 commit。

用 Annotated 声明依赖（而不是默认值=Depends(...)）：
- 参数签名里没有函数调用，Ruff B008 不会误报；
- 符合 FastAPI 现代写法，类型检查器也能看到真实类型。
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.services.conversation import ConversationService
from app.services.ticket import TicketService

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


async def get_ticket_service(session: DatabaseSession) -> TicketService:
    return TicketService(session)


async def get_conversation_service(session: DatabaseSession) -> ConversationService:
    return ConversationService(session)
