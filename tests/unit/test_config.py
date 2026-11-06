from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy.engine import make_url

from app.core.config import PROJECT_ROOT, Settings


def test_env_file_path_is_independent_of_cwd():
    env_file = Settings.model_config.get("env_file")
    assert isinstance(env_file, str)
    assert Path(env_file).is_absolute()
    assert Path(env_file).parent == PROJECT_ROOT


def test_database_url_percent_encodes_credentials():
    settings = Settings(postgres_password=SecretStr("p@ss:w/rd#?"), postgres_host="db.example.com")
    parsed = make_url(settings.database_url)
    assert parsed.password == "p@ss:w/rd#?"
    assert parsed.host == "db.example.com"
    assert not settings.database_url.startswith("postgresql+asyncpg://copilot:p@")


def test_alembic_url_escapes_configparser_interpolation():
    settings = Settings(postgres_password=SecretStr("p@ss"))
    assert "%40" in settings.database_url
    assert "%%40" in settings.database_url_for_alembic


@pytest.mark.parametrize("env", ["local", "staging", "production"])
def test_environment_gate(env: str):
    if env == "local":
        assert Settings(app_env=env, postgres_password=SecretStr("copilot")).app_env == env
    else:
        with pytest.raises(ValidationError):
            Settings(app_env=env, postgres_password=SecretStr("copilot"))
        assert Settings(app_env=env, postgres_password=SecretStr("strong-secret")).app_env == env
