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

## 当前进度（第一周 Day 1–6）

- Day 1：FastAPI 入口、`/health` liveness 探针、`uv.lock`、首次提交。
- Day 2：Pydantic Settings、`.env.example`、统一日志与异常响应、Ruff / mypy / pytest、`/health/ready` readiness 探针。
- Day 3：SQLAlchemy Async Engine、Alembic 异步迁移、pgvector 容器（宿主机端口 15433）。
- Day 4：5 张核心业务表 + Repository / Service + 工单幂等雏形。
- Day 6：Dockerfile / 完整 compose 栈（自动迁移 + 应用健康检查）/ CI 门禁 / 工程化加固。

当前分层：

```text
API        FastAPI + RequestContextMiddleware（/health, /health/ready）
  ↓ 依赖注入 AsyncSession（请求级 Unit of Work：成功统一 commit，异常统一 rollback）
Service    ConversationService / TicketService（业务规则、幂等；只 flush 不 commit）
  ↓
Repository 只做数据访问，不含 API 逻辑
  ↓
Models     users / conversations / documents / tool_execution_logs / tickets
```

工单幂等的三层防线：稳定幂等键（认证主体 + 业务参数 SHA-256，客户端不可传）→ 快速路径回放并校验归属 → 数据库唯一约束兜底，用 SAVEPOINT 只回滚冲突插入段后对账。`tool_execution_logs` 与 `tickets` 分表，为阶段 6 的审批恢复与崩溃对账留出锚点。

工程化约定：

- 请求关联 ID：复用可信 `X-Request-ID`（白名单校验），响应头与 JSON 日志统一携带，异常响应也带 `request_id`。
- 配置：`SecretStr` 存密码、`URL.create` 做转义、`.env` 按包位置绝对路径读取；非 local 环境禁用默认弱口令。
- 可观测：结构化 JSON 日志、访问耗时日志、5xx 异常链记录。
- 数据：PostgreSQL 用 JSONB（模型 `with_variant` 保持 SQLite 可测），`(conversation_id, created_at)` 复合索引。
- 门禁：`uv.lock` 锁定、`ruff check` / `ruff format --check` / `mypy` / `pytest` / `alembic check` 全部进 CI。

## 启动方式

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
uv sync
uv run alembic upgrade head   # 从空库建表（0001 → 0004）
uv run uvicorn app.main:app --reload
```

或者一键启动完整栈（postgres + 自动迁移 + app）：

```bash
docker compose up -d --build
```

验证：

- http://127.0.0.1:8000/health 返回健康状态
- http://127.0.0.1:8000/health/ready 数据库可达时返回 200，否则 503
- http://127.0.0.1:8000/docs 可打开
- 响应头 `X-Request-ID` 可用于关联服务端日志

## 测试方式

```bash
uv run pytest -q -m "not integration"   # 无需 Docker 的单测
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests migrations
uv run alembic check
```

默认跳过真实 PostgreSQL 集成测试；需要时显式提供一次性测试库（库名须以 `_test` 结尾或 `test_` 开头，防止误删开发库）：

```bash
docker exec copilot-postgres psql -U copilot -d postgres -c "CREATE DATABASE copilot_test"
$env:COPILOT_TEST_DATABASE_URL = "postgresql+asyncpg://copilot:copilot@127.0.0.1:15433/copilot_test"
uv run pytest -m integration -q
```

集成测试包含**两个独立连接并发提交同一工单**的场景，验证唯一约束兜底而非仅靠应用层判断。

CI（`.github/workflows/ci.yml`）在每次 push / PR 执行：lint、格式、类型、单测，以及用 pgvector 服务容器从空库跑 `alembic upgrade head` + `alembic check`。

## 限制

- 当前处于第一周（阶段 1–2），还没有 API 业务路由、Agent、RAG、MCP、审批与 Trace 导出。
- 工单创建目前由 Service 直接写库，未经过 MCP 与人工审批；执行记录表已按阶段 6 的需要预留。
- **认证尚未实现**：`created_by` 仍由调用方提供，Service 已做会话归属与幂等键归属校验，但真正的可信主体要在阶段 6 认证接入后由依赖注入（不能由模型或请求体自报）。Day 5 的 API 层会以本地演示身份依赖注入该字段。
- `status` / `priority` / `role` 用 `String` + Python 侧枚举校验而非数据库 CHECK 约束，换取早期迭代免迁移；阶段 6 稳定后可考虑收紧。
- 崩溃恢复、工具超时/重试、故障注入尚未实现（阶段 6/9）。

## 架构

（随阶段推进补充架构图与时序图）
