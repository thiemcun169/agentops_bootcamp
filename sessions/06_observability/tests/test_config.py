"""Offline tests: no API key and no network needed."""
import pytest
from pydantic import ValidationError

from research_assistant.core.config import Settings


def test_env_var_overrides_and_key_is_masked(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    settings = Settings(_env_file=None, openai_api_key="test-key", tavily_api_key="test-key")
    assert settings.app_env == "staging"
    assert "test-key" not in str(settings.model_dump())  # SecretStr never prints the value


def test_missing_key_fails_at_startup(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValidationError, match="openai_api_key"):
        Settings(_env_file=None, tavily_api_key="test-key")


def test_unknown_environment_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", openai_api_key="k", tavily_api_key="k")


PINNED_SNAPSHOTS = {"openai:gpt-6-luna"}  # IDs listed under "Snapshots" on the provider's model page


def test_model_is_a_pinned_snapshot():
    model = Settings(_env_file=None, openai_api_key="k", tavily_api_key="k").model
    assert model in PINNED_SNAPSHOTS  # not an alias such as "gpt-5.4-mini"


def test_prompt_comes_from_the_production_label():
    settings = Settings(_env_file=None, openai_api_key="k", tavily_api_key="k")
    assert (settings.prompt_name, settings.prompt_label) == ("research-assistant", "production")


def test_incidents_are_refused_in_production():
    with pytest.raises(ValidationError, match="INCIDENT"):
        Settings(_env_file=None, openai_api_key="k", tavily_api_key="k", app_env="prod", incident=1)


def test_checkpointer_defaults_to_memory_and_rejects_typos():
    settings = Settings(_env_file=None, openai_api_key="k", tavily_api_key="k")
    assert settings.checkpointer == "memory" and settings.db_host == "localhost"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, openai_api_key="k", tavily_api_key="k", checkpointer="postgresql")


def test_db_url_uses_the_service_name_and_hides_the_password():
    settings = Settings(_env_file=None, openai_api_key="k", tavily_api_key="k", checkpointer="postgres",
                        db_host="postgres", postgres_password="p@ss word")
    assert "host=postgres" in settings.db_url and "port=5432" in settings.db_url
    assert "p@ss word" not in str(settings.model_dump())  # SecretStr: printed settings never show it


def test_db_tls_mode_is_passed_to_the_driver():
    local = Settings(_env_file=None, openai_api_key="k", tavily_api_key="k")
    cloud = Settings(_env_file=None, openai_api_key="k", tavily_api_key="k", db_sslmode="require")
    assert "sslmode=prefer" in local.db_url and "sslmode=require" in cloud.db_url  # Cloud Run sets DB_SSLMODE=require


def test_incident_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("INCIDENT", "2")  # compose.yaml passes a string
    assert Settings(_env_file=None, openai_api_key="k", tavily_api_key="k").incident == 2
