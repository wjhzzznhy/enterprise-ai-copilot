FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

# 先复制依赖清单，最大化 Docker 层缓存；uv.lock 保证可复现构建
COPY pyproject.toml uv.lock README.md ./
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

# 项目没有 build-system，uv 按 non-package 处理，只装依赖
RUN uv sync --frozen --no-dev \
    && groupadd --system app \
    && useradd --system --gid app app \
    && chown -R app:app /app

USER app
EXPOSE 8000

# 直接执行 venv 里的可执行文件，运行时不再依赖 uv 与其缓存目录
CMD ["/app/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
