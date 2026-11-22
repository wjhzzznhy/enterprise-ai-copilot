import re
import time

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.logging import get_logger
from app.core.request_context import new_request_id, request_id_var

log = get_logger("access")

# 白名单校验：防止外部输入造成日志伪造与响应头注入（协议约定，不做成配置项）。
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个请求生成/复用关联 ID，注入日志上下文、request.state 与响应头。

    用 BaseHTTPMiddleware 的 dispatch 写法：只面对 Request / Response，不碰 ASGI 协议细节。
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        incoming = request.headers.get("X-Request-ID")
        request_id = (
            incoming if incoming and _REQUEST_ID_PATTERN.fullmatch(incoming) else new_request_id()
        )

        # request.state 给路由用；ContextVar 给日志 Filter 等拿不到 Request 的深层代码用。
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        # 未捕获异常时没有 Response，状态记为 None，由 ServerErrorMiddleware 兜底 500。
        status_code: int | None = None

        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            log.info(
                "request completed method=%s path=%s status=%s duration_ms=%s",
                request.method,
                request.url.path,
                status_code,
                round((time.perf_counter() - started) * 1000, 2),
            )
            # 先打日志再 reset：RequestIdFilter 还要读这个 ContextVar。
            request_id_var.reset(token)
