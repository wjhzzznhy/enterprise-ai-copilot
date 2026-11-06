from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core import database as app_database
from app.core import logging as app_logging
from app.core.config import get_settings
from app.core.database import dispose_engine
from app.core.exceptions import AppError

app_logging.setup_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log = app_logging.get_logger(__name__)
    log.info("%s 启动，版本 %s", settings.app_name, settings.app_version)
    yield
    await dispose_engine()
    app_logging.get_logger(__name__).info("应用已关闭")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="面向企业内部员工的 IT 支持与知识服务平台",
    lifespan=lifespan,
)


# 注册到全局：所有未被局部捕获的 AppError 都走这一条出口，保证响应结构一致
# 用装饰器注册而非 add_exception_handler：后者对异常子类的类型标注过严，mypy 不通过
@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    """统一业务异常响应结构：{"error": {"code", "message"}}。

    面试考点：为什么不直接抛 HTTPException？
    - AppError 携带业务错误码（code），前端可据此做分支逻辑，
      而 HTTP 状态码粒度太粗（比如 404 无法区分"工单不存在"和"文档不存在"）。
    - 处理器提取为模块级普通函数而非闭包注册，
      是为了让它在测试中可以被独立构造的小应用复用与触发。
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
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
