"""The FastAPI application: start-up and shutdown (lifespan), middleware, error handlers, routers and the demo UI.

Run:  uv run fastapi dev      development: auto-reload, binds 127.0.0.1
      uv run fastapi run      serving: no reload, binds 0.0.0.0 (entrypoint set in pyproject.toml)
      docker run --env-file .env -p 8000:8000 agent-api:0.6.0     one container, in-memory checkpointer
      docker compose up -d --build                                 with Postgres (CHECKPOINTER=postgres)
      gcloud run deploy agent-api --image=…                        Cloud Run (README, Session 04)
"""
import logging
import os
import re
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from opentelemetry import metrics, trace
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import SecretStr

from research_assistant.agent.agent import build_agent, load_prompt, prompt_label
from research_assistant.api.deps import get_current_user
from research_assistant.api.errors import add_error_handlers, problem_response
from research_assistant.api.routers import auth, health, info, runs, sessions
from research_assistant.core.config import PROJECT_DIR, get_settings
from research_assistant.core.langfuse import init_langfuse
from research_assistant.core.logging import request_id_var, setup_logging, user_id_var
from research_assistant.core.telemetry import setup_telemetry
from research_assistant.schemas import Info
from research_assistant.services.accounts import MemoryAccounts, PostgresAccounts
from research_assistant.services.sessions import MemorySessionStore, PostgresSessionStore

logger = logging.getLogger("research_assistant.api")
settings = get_settings()  # read once at import: the middleware below needs the CORS origins


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once: everything before `yield` at start-up, everything after it at shutdown."""
    setup_logging(settings.log_level, settings.log_format, settings.gcp_project, otel_log_handler)
    started = time.perf_counter()
    if not settings.jwt_secret.get_secret_value():
        if settings.app_env == "prod":  # every instance must sign with the same secret: it comes from Secret Manager
            raise RuntimeError("JWT_SECRET is required when APP_ENV=prod")
        settings.jwt_secret = SecretStr(secrets.token_hex(32))  # dev: sign-ins end when the process restarts
        logger.warning("JWT_SECRET not set: using a random secret for this process")
    langfuse = init_langfuse(settings)  # Session 06: traces and prompt; uses the TracerProvider of setup_telemetry
    prompt = load_prompt(settings)  # stop at start-up if the label does not exist (never run an unknown prompt)
    pool = None
    if settings.checkpointer == "postgres":
        # One pool for the checkpointer and the session table. autocommit + dict_row: required by AsyncPostgresSaver.
        # check: a connection broken by a database restart is replaced before a request gets it.
        pool = AsyncConnectionPool(settings.db_url, open=False, max_size=10, check=AsyncConnectionPool.check_connection,
                                   kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
        await pool.open(wait=True, timeout=10)  # fail at start-up (container exits), not on the first request
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()  # creates the checkpoint tables once; safe to call on every start
        sessions, accounts = PostgresSessionStore(pool), PostgresAccounts(pool)
    else:
        checkpointer, sessions, accounts = InMemorySaver(), MemorySessionStore(), MemoryAccounts()
    await sessions.setup()
    await accounts.setup()
    app.state.pool = pool  # /ready runs SELECT 1 on it
    app.state.agent = build_agent(settings, checkpointer)  # one graph; the prompt is read per run
    app.state.sessions = sessions
    app.state.accounts = accounts
    app.state.info = Info(service="research-assistant", version=version("research-assistant"),
                          app_env=settings.app_env, model=settings.model, prompt=prompt_label(prompt),
                          revision=os.environ.get("K_REVISION"),  # set by Cloud Run; None when run locally
                          git_sha=os.environ.get("GIT_SHA"))  # Session 05: set by the deploy workflow
    app.state.accepting = True
    logger.info("agent ready in %.0f ms: model=%s prompt=%s checkpointer=%s git_sha=%s",
                (time.perf_counter() - started) * 1000, settings.model, app.state.info.prompt,
                settings.checkpointer, app.state.info.git_sha)
    yield
    app.state.accepting = False  # /ready answers 503 while the last requests finish
    if pool is not None:
        await pool.close()
    langfuse.shutdown()  # send the last traces before the process exits
    trace.get_tracer_provider().force_flush()
    metrics.get_meter_provider().force_flush()
    logger.info("shutdown complete: checkpointer=%s", settings.checkpointer)


app = FastAPI(title="Research Assistant API", version=version("research-assistant"), lifespan=lifespan,
              description="The research agent as an HTTP service: one session per conversation, each run streamed "
                          "as Server-Sent Events.")

otel_log_handler = setup_telemetry(app, settings)  # Session 06: before the first request, once per process

REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")  # a client-sent id is reused only if it is safe to log


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Give every request an id (header X-Request-ID), time it, and log one line when the response starts."""
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if REQUEST_ID.match(incoming) else uuid.uuid4().hex[:12]
    request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # a bug: full traceback in the log, a short problem body (no stack trace) for the client
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        response = problem_response(500, "Unexpected error. Quote the request_id when reporting it.",
                                    request.url.path)
    ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    # Session 04, public URL: the browser must not sniff types, frame the UI, or leak the URL to other sites
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                             "Referrer-Policy": "same-origin"})
    user_id_var.set(getattr(request.state, "user_id", "-"))  # set by get_current_user, if the route needed a token
    logger.info("%s %s -> %d (%.0f ms)", request.method, request.url.path, response.status_code, ms,
                extra={"event": "http.request", "method": request.method, "path": request.url.path,
                       "status": response.status_code, "ms": round(ms)})
    return response


# Added last = runs first: a browser's preflight (OPTIONS) is answered before the request_id middleware.
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"],
                   allow_headers=["Authorization", "Content-Type", "X-Request-ID"], expose_headers=["X-Request-ID"])
add_error_handlers(app)

api_v1 = APIRouter(prefix="/v1", dependencies=[Depends(get_current_user)])  # every /v1 route needs a signed-in user
api_v1.include_router(info.router)
api_v1.include_router(sessions.router)
api_v1.include_router(runs.router)
app.include_router(api_v1)
app.include_router(auth.router)  # /auth/*: no token needed (this is where the token comes from)
app.include_router(health.router)
app.mount("/ui", StaticFiles(directory=PROJECT_DIR / "static", html=True), name="ui")


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse("/ui/")
