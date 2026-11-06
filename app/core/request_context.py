from contextvars import ContextVar
from uuid import uuid4

# 三种 ID 不要混用：request_id（一次 HTTP 请求）、conversation_id（业务会话）、
# thread_id（LangGraph 工作流线程）。这里只负责 request_id。
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def new_request_id() -> str:
    return f"req_{uuid4().hex[:16]}"


def get_request_id() -> str:
    return request_id_var.get() or "-"
