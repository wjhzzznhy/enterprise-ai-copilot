"""健康检查与统一异常响应的测试。

工程化要求：测试必须触发真实的目标路径，不能只测"另一个接口恰好返回 200"。
"""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import database as app_database
from app.core.exceptions import AppError, NotFoundError
from app.main import app, app_error_handler

client = TestClient(app)


# ---------------------------------------------------------------------------
# Liveness / Readiness
# ---------------------------------------------------------------------------


def test_health_returns_ok():
    """/health 是 liveness 探针：只验证进程存活，不依赖数据库。"""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_request_id_is_propagated_from_trusted_header():
    resp = client.get("/health", headers={"X-Request-ID": "gateway-req-001"})
    assert resp.headers["X-Request-ID"] == "gateway-req-001"


def test_invalid_request_id_is_replaced():
    """不受信任的长 ID 不能进入响应头与日志，避免注入与日志伪造。"""
    resp = client.get("/health", headers={"X-Request-ID": "x" * 200})
    assert resp.headers["X-Request-ID"].startswith("req_")
    assert len(resp.headers["X-Request-ID"]) <= 20


@pytest.fixture(name="fake_ping")
def fake_ping_fixture(monkeypatch) -> Callable[[bool], None]:
    """替换 ping_database，使 readiness 测试不依赖真实数据库。"""

    def _install(ok: bool) -> None:
        async def _ping() -> None:
            if not ok:
                raise ConnectionError("simulated database outage")

        # 通过模块路径打补丁：main.py 以 app_database.ping_database() 方式调用，
        # 因此替换 app.core.database.ping_database 即可生效
        monkeypatch.setattr(app_database, "ping_database", _ping)

    return _install


def test_ready_ok_when_database_reachable(fake_ping):
    fake_ping(ok=True)
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "checks": {"database": "ok"}}


def test_ready_returns_503_when_database_unreachable(fake_ping):
    """数据库不可达时必须返回 503，让负载均衡摘除实例而不是继续接流量。"""
    fake_ping(ok=False)
    resp = client.get("/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["checks"]["database"] == "unreachable"


# ---------------------------------------------------------------------------
# 统一异常处理器
# ---------------------------------------------------------------------------


def make_error_client() -> TestClient:
    """构造一个只包含异常处理器和一条触发路由的独立测试应用。

    为什么不直接在生产 app 上加测试路由？
    - 测试代码不应该修改生产 app 的路由表（污染 /docs、影响其他测试）；
    - 但处理器本身必须被真实触发一次，验证完整的
      "抛出 AppError → 处理器 → JSON 结构" 链路。
    """
    test_app = FastAPI()
    # Starlette 对 add_exception_handler 的类型标注过严（要求 Exception 逆变位），
    # 传入子类处理器在运行时完全正确，这里显式忽略该误报
    test_app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]

    @test_app.get("/boom")
    async def boom() -> None:
        raise NotFoundError()

    return TestClient(test_app, raise_server_exceptions=False)


def test_app_error_handler_shape():
    resp = make_error_client().get("/boom")
    assert resp.status_code == 404
    body = resp.json()
    # 错误响应必须是固定结构，前端依赖 code 做分支、依赖 request_id 关联日志
    assert set(body.keys()) == {"error", "request_id"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == NotFoundError.message
    assert resp.headers["X-Request-ID"] == body["request_id"]
