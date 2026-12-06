# syntax=docker/dockerfile:1
# Multi-stage build: uv and the build cache stay in "build"; "runtime" gets only the app and its .venv.

# uv as a pinned image, copied in below (no pip install uv)
FROM ghcr.io/astral-sh/uv:0.13.6 AS uv

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
COPY --from=uv /uv /uvx /bin/
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
# 1) dependencies only: this layer is rebuilt only when pyproject.toml or uv.lock change
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project
# 2) the code: a code change rebuilds from here
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

# 3) runtime: a fresh slim image that receives only /app (code + .venv) and runs as a normal user, not root
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
RUN groupadd --system app && useradd --system -g app app
WORKDIR /app
COPY --from=build --chown=app:app /app /app
ENV PATH="/app/.venv/bin:$PATH"
USER app
EXPOSE 8000
# liveness only: the slim image has no curl, Python is already there
# Session 04: the port comes from PORT (Cloud Run sets 8080; fastapi run reads PORT, default 8000).
# Docker uses this check locally; on Cloud Run the probes are declared on the service (gcloud run deploy).
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', '8000')}/health\", timeout=4)"]
# exec form: fastapi is PID 1 and receives SIGTERM from docker stop
CMD ["fastapi", "run"]
