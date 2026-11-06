from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# 配置文件以包位置定位，而不是依赖当前工作目录：
# 从父目录启动 uvicorn、systemd、容器 WORKDIR 变化时都能读到同一个 .env
PROJECT_ROOT = Path(__file__).resolve().parents[2]

_WEAK_PASSWORDS = frozenset({"", "copilot", "changeme", "password", "postgres"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 应用
    app_name: str = "Enterprise AI Copilot"
    app_version: str = "0.1.0"
    app_env: str = "local"
    debug: bool = False
    log_level: str = "INFO"

    # 数据库
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_user: str = "copilot"
    postgres_password: SecretStr = SecretStr("copilot")
    postgres_db: str = "copilot"
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: float = 5.0
    db_pool_recycle: int = 1800
    db_statement_timeout_ms: int = 10_000
    readiness_timeout_seconds: float = 2.0

    @model_validator(mode="after")
    def reject_default_credentials_outside_local(self) -> "Settings":
        """本地开发允许默认弱口令；预发/生产必须显式配置，避免"默认安全"缺失。"""
        if self.app_env.lower() in {"staging", "production", "prod"} and (
            self.postgres_password.get_secret_value() in _WEAK_PASSWORDS
        ):
            raise ValueError("预发/生产环境必须通过环境变量设置强数据库密码")
        return self

    @property
    def database_url(self) -> str:
        # 用 URL.create 做百分号编码：密码含 @ : / # ? % 时不会破坏 URL 解析
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    @property
    def database_url_for_alembic(self) -> str:
        # alembic 用 configparser 读 sqlalchemy.url，% 是插值符，必须加倍转义
        return self.database_url.replace("%", "%%")


@lru_cache
def get_settings() -> Settings:
    return Settings()
