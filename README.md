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

## V1 范围与已知边界

V1 的目标是跑通一条**有业务约束的工单创建链路**，并证明它在重复提交、并发请求、审批暂停与恢复下不产生重复副作用。范围按「可靠性闭环优先」收敛：先做权限、审批、幂等、审计，RAG 深度调优、多租户、复杂权限模型不在 V1 内。

### 当前边界（截至 W2，2026-11-13）

| 边界 | 现状 | 设计取舍 | 收紧时机 |
|---|---|---|---|
| 认证主体 | 本地演示身份由 API 层依赖注入；Service 已做会话归属与幂等键归属校验 | **可信主体永远由服务端上下文给出，不接受模型或请求体自报**；生产需接真实认证后才暴露写操作 | W4 权限校验 |
| 工单创建路径 | 由 Service 直接写库，未经过 MCP 与人工审批 | 先验证业务规则与幂等正确性，再替换执行通道；`approval_requests` 与 `tool_execution_logs` 已按契约预留，接入时不改业务表结构 | W4 审批、W5 MCP |
| 状态字段 | `status` / `priority` / `role` 用 `String` + Python 侧枚举校验 | 换取早期迭代免迁移；代价是约束不在数据库层 | W5 后稳定再考虑 CHECK |
| Agent / RAG / MCP / SSE / Trace | 按 W3–W9 顺序接入 | 各模块通过公开契约连接，不反向依赖既有业务表；LangGraph Checkpoint、业务事实、观测数据三者分治 | 见实施指引第 3 章排期 |

`thread_id` 由 `conversation_id` 经 UUIDv5 稳定派生，与 `conversation_id`、`request_id` 三者不混用；`ticket_no` 是 `idempotency_key` 的纯函数。这些是刻意定稿的决策，不是待办事项。

### 明确不做（V1）

- Supervisor 多 Agent / 自由规划：业务路由由确定规则固定，LLM 只负责需要语言理解与生成的部分。
- 长期向量记忆、自动 Prompt 修改、通用可靠性框架、自建观测/评测平台、复杂多租户。
- OCR、复杂 Excel、网页采集。
- **不为演示编造指标**：所有数字来自可复现的测试命令；未测出的指标标注「待实测」，不写估算值。

### 实测指标

| 指标 | 口径 / 复现命令 | 结果 |
|---|---|---|
| 并发重复提交无重复工单 | `uv run pytest -m integration -q`，两个独立连接并发提交同一工单 | 通过（唯一约束兜底，非仅应用层判断） |
| 迁移一致性 | `uv run alembic upgrade head` 从空库 + `uv run alembic check` | 通过 |
| 代码门禁 | Ruff / 格式 / mypy / pytest | CI 全绿 |
| 检索召回率 / 引用准确率 | W7 固定问答测试集 | `[待实测]` |
| 端到端 P95 延迟 / 测试覆盖率 | W9 | `[待实测]` |

### 复核方式

全新环境执行 `docker compose up -d --build`，访问 `/health`、`/health/ready` 与 `/docs`，再按「测试方式」一节跑单测与集成测试；任何指标都可用上述命令复现。

## 数据模型演进契约（2026-11-12 决策记录）

当前 5 张核心表锁定，**本阶段不新建表、不加列、不产生新迁移**。以下决策已定稿并按阶段落地，避免口头约定在阶段 6 变成数据回填：

| 决策 | 结论 | 落地阶段 |
|---|---|---|
| D1 `thread_id` 映射 | 业务会话与工作流线程 1:1；`thread_id` 由 `conversation_id` 经 UUIDv5 稳定派生（`derive_thread_id`），不是运行时随机值，也不复用 `conversation_id` | 阶段 3 落为 `conversations.thread_id` 唯一列 |
| D2 审批归属 | 审批是执行前的事实，与工单状态分离：独立 `ApprovalStatus` 枚举 + `approval_requests` 表；`TicketStatus` 只保留执行后结果态；**拒绝与超时同样要落一条审批审计记录** | 阶段 6 |
| D3 业务单号 | `ticket_no` 是 `idempotency_key` 的纯函数，不含日期与随机数；日期由 `created_at` 承载 | 已修复 |

D1 代价：一个会话只能有一条工作流线程。将来要支持并行线程或"重开工作流"，改为 `conversation_threads` 映射表并做迁移。D2 同时明确：过程/重试/对账以 `tool_execution_logs.status` 为准，`tickets.status` 只是业务投影。

按阶段的表/列演进（Checkpoint 由 LangGraph Checkpointer 独立管理、Trace 由 Langfuse 与 `trace-v1` 契约管理，**都不混入业务表**）：

| 阶段 | 变更 |
|---|---|
| 3（一次 `0005` 迁移） | `conversations.thread_id` 唯一列；`tool_execution_logs` 补 `request_id` / `trace_id` / `started_at` / `finished_at` / `retryable` / `error_message`；`tickets` 补 `external_system` / `external_ticket_id` |
| 4 | `parent_chunks` / `child_chunks`（向量与引用定位）、`documents` 补可见范围与索引状态 |
| 6 | `approval_requests`；扩 `ToolExecutionStatus` 状态机（超时 / 待对账 / 待审批 / 拒绝） |
| 7 | `messages`（SSE `event_id` 断线恢复） |
| 8 | Trace 导出按 `trace_id` 关联执行记录 |

幂等边界：`idempotency_key` 由「会话 + 可信主体 + 业务参数」派生，跨会话视为不同操作；接入第二个有副作用工具时，必须把 `tool_name` 纳入派生输入。

## 架构

（随阶段推进补充架构图与时序图）
