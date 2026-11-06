from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 应用
    app_name: str = "Enterprise AI Copilot"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"

    # 数据库
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_user: str = "copilot"
    postgres_password: str = "copilot"
    postgres_db: str = "copilot"
    db_echo: bool = False

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
