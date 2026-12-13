"""Settings read from environment variables, then from the session's `.env` (pydantic-settings).

12-factor config: the code is identical in dev, staging and prod; only the source of the values changes.
Dev: `.env` (Compose passes it with env_file). Cloud Run: each Secret Manager secret becomes an environment variable
of the container when an instance starts. A real environment variable wins over the same key in `.env`.
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from psycopg.conninfo import make_conninfo
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# src/research_assistant/core/config.py -> the session folder. `.env` is found from there, so the server
# starts the same way whatever the current directory is (Session 01 read a cwd-relative ".env").
PROJECT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_DIR / ".env", extra="ignore")

    app_env: Literal["dev", "staging", "prod"] = "dev"
    openai_api_key: SecretStr = Field(min_length=1)  # required: the app stops at start-up without it
    tavily_api_key: SecretStr = Field(min_length=1)
    model: str = "openai:gpt-6-luna"  # listed as a snapshot on the model page (no dated variant)
    max_search_results: int = 3
    log_level: str = "INFO"
    # USD per 1M tokens for gpt-6-luna, https://developers.openai.com/api/docs/models/gpt-6-luna
    price_input_per_mtok: float = 0.10
    price_output_per_mtok: float = 0.50
    # ── Serving (new in Session 02) ──
    run_timeout_s: int = 120  # one run normally takes 5-20 s
    cors_origins: list[str] = []  # browser origins allowed to call the API, e.g. ["http://localhost:5500"]
    # ── Storage (new in Session 03) ──
    # memory: conversations live in the process (lost on restart; tests and `fastapi dev` without a database)
    # postgres: conversations and sessions are stored in PostgreSQL and survive a container restart
    checkpointer: Literal["memory", "postgres"] = "memory"
    db_host: str = "localhost"  # Compose: the service name "postgres"; Cloud Run: the internal IP of the Postgres VM (10.x.x.x)
    db_port: int = 5432
    # TLS to Postgres. prefer: TLS if the server offers it (the local Compose Postgres does not).
    # Cloud Run sets require: the VM's pg_hba.conf accepts only TLS connections (hostssl).
    db_sslmode: Literal["disable", "prefer", "require", "verify-ca", "verify-full"] = "prefer"
    postgres_user: str = "agent"  # same variable names as the postgres image (POSTGRES_PASSWORD is in .env)
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "agent"

    # ── Accounts and quotas (new in Session 04): the URL is public, the model key is yours ──
    jwt_secret: SecretStr = SecretStr("")  # signs the access tokens; required when APP_ENV=prod (Secret Manager)
    access_token_minutes: int = 720        # a sign-in lasts 12 hours (or until Sign out)
    sign_in_max_failures: int = 5          # wrong passwords in a row for one username, then...
    sign_in_lock_minutes: int = 15         # ...that username cannot sign in for this long (429): no password guessing
    invite_code: SecretStr = SecretStr("")  # empty: anyone can sign up (up to MAX_USERS); set: sign-up needs the code
    max_users: int = 20                    # accounts that can exist; sign-up answers 403 after that
    runs_per_user_per_day: int = 10        # a run is several model and search calls: this caps one user
    runs_per_day: int = 30                 # all users together (UTC day): 30 runs x ~3 searches stays near Tavily free 1,000/month

    # ── Langfuse (new in Session 07): traces, the prompt, evaluation ──
    # Empty keys: no tracing and no prompt (the tests). The service refuses to start without its prompt.
    langfuse_public_key: SecretStr = SecretStr("")
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: str = "https://cloud.langfuse.com"  # EU region; US: https://us.cloud.langfuse.com
    # The environment of every trace. Laptop: development; the deployed service: production (what the online
    # evaluators score). Experiments are always recorded as sdk-experiment, so they never mix with production.
    langfuse_tracing_environment: str = "development"
    # Which version of the prompt this process runs: the one carrying this label in Langfuse Prompt Management.
    # Moving the label (promote, roll back) changes the prompt of the running service within PROMPT_CACHE_TTL_S.
    prompt_name: str = "research-assistant"
    prompt_label: str = "production"
    prompt_version: int | None = None  # the eval gate tests one exact version (overrides the label)
    prompt_cache_ttl_s: int = 60      # the SDK serves the cached prompt and refreshes it in the background
    # ── Session 08: cost and latency levers. Defaults = the Session 07 behaviour; change one, run an experiment ──
    reasoning_effort: Literal["none", "low", "medium", "high", "xhigh"] | None = None  # None: the model's default
    max_searches: int | None = None        # web_search calls allowed per run (ToolCallLimitMiddleware)
    search_content_chars: int = 500        # characters kept from each search result (what the model reads)
    openai_base_url: str | None = None     # an AI gateway in front of OpenAI, e.g. http://localhost:4000 (LiteLLM)
    model_timeout_s: float | None = None   # give up on one model call after N s and retry it (None: SDK default, 600 s)

    @property
    def db_url(self) -> str:
        """libpq connection string (make_conninfo quotes special characters); never log it: it holds the password."""
        return make_conninfo(host=self.db_host, port=self.db_port, user=self.postgres_user,
                             password=self.postgres_password.get_secret_value(), dbname=self.postgres_db,
                             sslmode=self.db_sslmode)


@lru_cache  # read .env once per process, not on every request
def get_settings() -> Settings:
    return Settings()
