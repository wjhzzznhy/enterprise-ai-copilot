import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core import database as app_database
from app.core import logging as app_logging
from app.core.config import get_settings
from app.core.database import dispose_engine
from app.core.exceptions import AppError
from app.core.middleware import RequestContextMiddleware
from app.core.request_context import get_request_id

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 日志在 lifespan 初始化，不在模块导入期，避免影响测试进程
    app_logging.setup_logging()
    log = app_logging.get_logger(__name__)
    log.info("%s 启动，版本 %s，环境 %s", settings.app_name, settings.app_version, settings.app_env)
    yield
    await dispose_engine()
    log.info("应用已关闭")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="面向企业内部员工的 IT 支持与知识服务平台",
    lifespan=lifespan,
)
app.add_middleware(RequestContextMiddleware)
# 业务路由统一挂在 /api/v1 下；/health 系列保持在根路径供探针使用
app.include_router(api_router)


# 注册到全局：所有未被局部捕获的 AppError 都走这一条出口，保证响应结构一致
# 用装饰器注册而非 add_exception_handler：后者对异常子类的类型标注过严，mypy 不通过
@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    """统一业务异常响应：{"error": {...}, "request_id": "..."}。

    - 带 request_id 让前端报错能直接关联到服务端日志；
    - 5xx 记录完整异常链，避免"静默 500"无从排查。
    """
    level = logging.ERROR if exc.status_code >= 500 else logging.WARNING
    app_logging.get_logger(__name__).log(
        level,
        "business error code=%s status=%s",
        exc.code,
        exc.status_code,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    request_id = get_request_id()
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {"code": exc.code, "message": exc.message},
            "request_id": request_id,
        },
        headers={"X-Request-ID": request_id},
    )


@app.get("/health")
async def health() -> dict:
    """Liveness 探针：进程本身活着即可返回，不检查外部依赖。

    与 /health/ready 的区分（K8s / Compose 健康检查的工程惯例）：
    - live 失败 → 重启容器；
    - ready 失败 → 只摘除流量，不重启（数据库挂了重启应用没有意义）。
    """
    return {"status": "ok"}


@app.get("/health/ready")
async def ready() -> JSONResponse:
    """Readiness 探针：验证关键外部依赖（当前为 PostgreSQL）可达。

    任何依赖检查失败都返回 503，让 Compose / 负载均衡摘除本实例，
    而不是带着"数据库不可用"的状态继续接流量。
    """
    log = app_logging.get_logger(__name__)
    try:
        await app_database.ping_database()
    except Exception:
        # exc_info=True 把堆栈打进日志，便于定位是网络、认证还是数据库本身的问题
        log.warning("readiness check failed: database unreachable", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "checks": {"database": "unreachable"}},
        )
    return JSONResponse(content={"status": "ok", "checks": {"database": "ok"}})
