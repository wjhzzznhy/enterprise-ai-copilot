"""API v1 路由汇总。

main.py 只 include 这一个 router，新增业务模块在这里登记，
避免应用入口随着路由数量膨胀。
"""

from fastapi import APIRouter

from app.api.routes import chat, conversations, tickets

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(tickets.router)
