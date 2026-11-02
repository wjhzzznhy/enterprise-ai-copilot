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

## 启动方式

```bash
uv sync
uv run uvicorn app.main:app --reload
```

验证：

- http://127.0.0.1:8000/health 返回健康状态
- http://127.0.0.1:8000/docs 可打开

## 测试方式

```bash
uv run pytest
```

## 限制

- 当前为阶段 1（工程骨架），仅包含 FastAPI 入口与健康检查，业务能力随阶段推进补充。

## 架构

（随阶段推进补充架构图与时序图）
