# Session 03 — Containerizing the Agent with Docker

In Session 02 the research agent became an HTTP service that runs with `uv run` on your laptop. Today you package
**the same service** as a **Docker image**, so it runs the same way on any machine, and you run it next to
**Postgres** so conversations survive a restart. Session 04 deploys this image.

![The six parts of the session](docs/images/lesson_map.png)

## What you do and what you learn

| # | You do | You learn | Rule to keep for production |
|---|---|---|---|
| [1](docs/01_first_dockerfile.md) | Write a first Dockerfile, run it, call `/health` | What an image and a container are; why `127.0.0.1` fails in a container | The server listens on `0.0.0.0` (`fastapi run`) |
| [2](docs/02_production_dockerfile.md) | Build the production `Dockerfile`, edit one line, rebuild | Layer cache, multi-stage build, non-root user | Dependencies before code; slim + multi-stage; `USER app`; pin versions |
| [3](docs/03_keys_at_runtime.md) | Run with keys from `.env`; bake a **fake** key into a test image and find it | Config at run time; a key in an image is public | Keys only at run time; `.env` in `.dockerignore`; a leaked key is revoked |
| [4](docs/04_health_and_stop.md) | Watch `(healthy)`, stop the container two ways | Health check, liveness vs readiness, SIGTERM | `HEALTHCHECK` on `/health`; `CMD` in exec form |
| [5](docs/05_compose_postgres.md) | Run agent + Postgres with Compose, restart, break it | Service names, startup order, volumes | `DB_HOST` = service name; `service_healthy`; data in a named volume |

## The files that matter today

| File | Challenge | What it is |
|---|---|---|
| `Dockerfile.naive` | 1 | The simplest Dockerfile that works (answer key) |
| `Dockerfile` | 2–4 | The production Dockerfile: each block has a comment saying why |
| `.dockerignore` | 2–3 | What never goes into the image (`.env`, virtual environments, `.git`, tests) |
| `compose.yaml` | 5 | `agent-api` + `postgres:18`, healthchecks, a named volume |
| `.env.example` | all | Template for `.env`: the keys and `POSTGRES_PASSWORD` (the only file with secrets) |

Everything else (`src/`, `static/`, `tests/`) is the Session 02 service. The only code change: `CHECKPOINTER=postgres`
stores sessions in Postgres, and `/ready` also checks the database.

**This folder is the answer key.** You work in **your own repository** from Session 02, write the Docker files
yourself and compare with this folder after each challenge.

## Follow the lab

One page per step. Each page says which files to read and what to notice, the commands to run, the real output to
expect, and why it works.

| Step | Page | Time |
|---|---|---|
| 0 | [Setup: install Docker, prepare your repository, run the tests](docs/00_setup.md) | before class |
| 1 | [The first Dockerfile](docs/01_first_dockerfile.md) | 0–10 |
| 2 | [Fast, small, non-root](docs/02_production_dockerfile.md) | 10–22 |
| 3 | [Keys at run time](docs/03_keys_at_runtime.md) | 22–30 |
| 4 | [Health check and graceful stop](docs/04_health_and_stop.md) | 30–37 |
| 5 | [The agent and Postgres with Compose](docs/05_compose_postgres.md) | 37–50 |
| + | [Go further (optional)](docs/06_go_further.md) · [Troubleshooting](docs/troubleshooting.md) | 50–60 |

Outputs in the pages are real: the whole lab was run from a fresh copy of the Session 02 repository, page by page
(Linux x86_64, Docker 29.2.1, 2026-12-13). Your timings will differ; the order of magnitude should not.

## Production checklist

What the lab added to the service, and where it lives:

| Rule | Where |
|---|---|
| Dependencies installed before the code is copied | `Dockerfile` block 1 |
| Slim base image, multi-stage build | `Dockerfile` `FROM … AS build`, `FROM … AS runtime` |
| uv, base image and packages pinned | `uv:0.13.6`, `@sha256:…`, `uv sync --locked` |
| Runs as a normal user | `Dockerfile` `USER app` |
| No key in the image; keys only at run time | `.dockerignore` (`.env`); `--env-file` / `env_file` locally, a secret manager in production |
| Each container gets only the secrets it needs | `compose.yaml`: Postgres gets `POSTGRES_PASSWORD` only |
| Listens on `0.0.0.0` | `CMD ["fastapi", "run"]` |
| Liveness health check | `Dockerfile` `HEALTHCHECK` → `/health` |
| Graceful stop | `CMD` in exec form; lifespan closes the database pool |
| Database found by service name, started first | `compose.yaml` `DB_HOST: postgres`, `service_healthy` |
| Sessions survive restarts | `CHECKPOINTER: postgres`, named volume `pgdata` |

## Tests

`uv run pytest -q` → `25 passed` in this folder. `tests/test_docker_files.py` checks the production rules: exec-form
`CMD`, `USER app`, `.env` in `.dockerignore`, `DB_HOST: postgres`, `service_healthy` in `compose.yaml`, and Postgres
getting only its password. In your repository these 4 tests fail until you add the files (Setup step 4).

## References

- Dockerfile https://docs.docker.com/reference/dockerfile/ · Build cache https://docs.docker.com/build/cache/ ·
  Multi-stage https://docs.docker.com/build/building/multi-stage/ · Build context https://docs.docker.com/build/concepts/context/
- Build secrets https://docs.docker.com/build/building/secrets/ · Storage and the writable layer
  https://docs.docker.com/engine/storage/drivers/ · Volumes https://docs.docker.com/engine/storage/volumes/
- uv in Docker https://docs.astral.sh/uv/guides/integration/docker/ · FastAPI in containers
  https://fastapi.tiangolo.com/deployment/docker/
- `docker stop` https://docs.docker.com/reference/cli/docker/container/stop/ · `HEALTHCHECK`
  https://docs.docker.com/reference/dockerfile/#healthcheck · Liveness and readiness
  https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
- Compose https://docs.docker.com/compose/intro/features-uses/ · Startup order
  https://docs.docker.com/compose/how-tos/startup-order/ · Postgres image https://hub.docker.com/_/postgres ·
  LangGraph persistence https://docs.langchain.com/oss/python/langgraph/persistence
