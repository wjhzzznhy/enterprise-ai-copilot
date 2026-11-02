from fastapi import FastAPI

app = FastAPI(
    title="Enterprise AI Copilot",
    version="0.1.0",
    description="面向企业内部员工的 IT 支持与知识服务平台",
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
