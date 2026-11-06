# Enterprise AI Copilot

面向企业内部员工的 IT 支持与知识服务平台。

## 问题

企业员工在使用内部系统时，需要频繁查阅运维知识、查询服务状态、创建故障工单。现有流程分散在多个系统里，缺乏统一的问答与操作入口。

## 功能（V1 规划）

- 基于 RAG 的企业知识问答，回答带可追溯引用
- 通过 MCP 调用外部业务工具：查询服务状态、创建故障工单
- 有副作用操作执行权限校验与人工审批（HITL）
- LangGraph 管理工作流状态、暂停与恢复
- 工具调用超时、重试、幂等、结果核验与审计
- FastAPI + SSE 推送执行过程
- Langfuse 观测与 Trace 导出

## 技术栈

Python 3.13 / uv / FastAPI / LangGraph / MCP / PostgreSQL + pgvector / SQLAlchemy 2.x / Alembic / Langfuse / Docker

> 注：指引原定 Python 3.12，因本机 Windows 安全策略阻止 uv 创建管理版 Python 的 junction 链接，经决策改用系统 Python 3.13（详见工作区《踩坑与经验记录》）。

## 当前进度（第一周 Day 1–4）

- Day 1：FastAPI 入口、`/health` liveness 探针、`uv.lock`、首次提交。
- Day 2：Pydantic Settings、`.env.example`、统一日志与异常响应、Ruff / mypy / pytest、`/health/ready` readiness 探针。
- Day 3：SQLAlchemy Async Engine、Alembic 异步迁移、pgvector 容器（宿主机端口 15433）。
- Day 4：5 张核心业务表 + Repository / Service + 工单幂等雏形 + 22 项自动化测试。

当前分层：

```text
API        FastAPI（/health, /health/ready）
  ↓ 依赖注入 AsyncSession
Service    ConversationService / TicketService（业务规则、事务提交、幂等）
  ↓
Repository 只做数据访问，不含 API 逻辑
  ↓
Models     users / conversations / documents / tool_execution_logs / tickets
```

工单幂等的三层防线：稳定幂等键（业务参数 SHA-256）→ 快速路径回放 → 数据库唯一约束兜底并回滚对账。`tool_execution_logs` 与 `tickets` 分表，为阶段 6 的审批恢复与崩溃对账留出锚点。

## 启动方式

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
uv sync
docker compose up -d          # PostgreSQL + pgvector，映射到 127.0.0.1:15433
uv run alembic upgrade head   # 从空库建表（0001 → 0003）
uv run uvicorn app.main:app --reload
```

验证：

- http://127.0.0.1:8000/health 返回健康状态
- http://127.0.0.1:8000/health/ready 数据库可达时返回 200，否则 503
- http://127.0.0.1:8000/docs 可打开

## 测试方式

```bash
uv run pytest -q              # 单元 + API 测试，用内存 SQLite，无需 Docker
uv run ruff check .
uv run mypy app tests
```

可选的真实 PostgreSQL 集成测试（默认跳过，需一次性测试库，URL 必须含 `test`）：

```bash
docker exec copilot-postgres psql -U copilot -d postgres -c "CREATE DATABASE copilot_test"
$env:COPILOT_TEST_DATABASE_URL = "postgresql+asyncpg://copilot:copilot@127.0.0.1:15433/copilot_test"
uv run pytest tests/integration -q
```

迁移与模型一致性：

```bash
uv run alembic check          # 输出 No new upgrade operations detected.
```

## 限制

- 当前处于第一周（阶段 1–2），还没有 API 业务路由、Agent、RAG、MCP、审批与 Trace 导出。
- 工单创建目前由 Service 直接写库，未经过 MCP 与人工审批；执行记录表已按阶段 6 的需要预留。
- PostgreSQL 并发事务、崩溃恢复等行为尚未做故障注入测试（阶段 6/9）。

## 架构

（随阶段推进补充架构图与时序图）
