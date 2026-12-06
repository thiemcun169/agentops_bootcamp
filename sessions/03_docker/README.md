# Session 03 — Containerizing the Agent with Docker

In Session 02 the research agent became an HTTP service that runs with `uv run` on your laptop. Today you package
**the same service** as a **Docker image**, so it runs the same way on any machine, and you run it next to
**Postgres** so conversations survive a restart. Session 04 deploys this image.

![The six parts of the session](docs/images/lesson_map.png)

## What you do and what you learn

| # | You do | You learn | Rule to keep for production |
|---|---|---|---|
| 1 | Write a first Dockerfile, run it, call `/health` | What an image and a container are; why `127.0.0.1` fails in a container | The server listens on `0.0.0.0` (`fastapi run`) |
| 2 | Build the production `Dockerfile`, edit one line, rebuild | Layer cache, multi-stage build, non-root user | Dependencies before code; slim + multi-stage; `USER app`; pin versions |
| 3 | Run with keys from `.env`; bake a **fake** key into a test image and find it | Config at run time; a key in an image is public | Keys only at run time; `.env` in `.dockerignore`; a leaked key is revoked |
| 4 | Watch `(healthy)`, stop the container two ways | Health check, liveness vs readiness, SIGTERM | `HEALTHCHECK` on `/health`; `CMD` in exec form |
| 5 | Run agent + Postgres with Compose, restart, break it | Service names, startup order, volumes | `DB_HOST` = service name; `service_healthy`; data in a named volume |

## The files that matter today

| File | Challenge | What it is |
|---|---|---|
| `Dockerfile.naive` | 1 | The simplest Dockerfile that works (answer key) |
| `Dockerfile` | 2–4 | The production Dockerfile: each block has a comment saying why |
| `.dockerignore` | 2–3 | What never goes into the image (`.env`, virtual environments, `.git`, tests) |
| `compose.yaml` | 5 | `agent-api` + `postgres:18`, healthchecks, a named volume |
| `.env.example`, `.env.db.example` | all | Templates for your keys and the database password |

Everything else (`src/`, `static/`, `tests/`) is the Session 02 service. The only code change: `CHECKPOINTER=postgres`
stores sessions in Postgres, and `/ready` also checks the database.

**This folder is the answer key.** Work in your own repository from Session 02 (branch `docker`) and compare after each
challenge.

## Setup

1. **Docker**: Docker Desktop (macOS, Windows) or Docker Engine with the Compose plugin (Linux). Before class, pull the
   base images (the first pull takes minutes):
   ```bash
   docker pull python:3.12 && docker pull python:3.12-slim && docker pull postgres:18
   ```
2. **Environment** (only for the tests):
   ```bash
   export UV_PROJECT_ENVIRONMENT=venvAO03 && uv sync --frozen          # macOS / Linux
   ```
   ```powershell
   $env:UV_PROJECT_ENVIRONMENT="venvAO03"; uv sync --frozen            # Windows PowerShell
   ```
3. **Keys**: copy `.env.example` to `.env` and fill in `OPENAI_API_KEY` and `TAVILY_API_KEY` (as in Session 01).
   Copy `.env.db.example` to `.env.db` and choose a password.
4. **Check**: `uv run pytest -q` → `24 passed` (no key, no Docker needed).

Two shell variables used below:
```bash
API=http://localhost:8000
ALICE="Authorization: Bearer alice-dev-token"
```
Port 8000 already used? Run with `-p 8003:8000` (or `API_PORT=8003` in `.env` for Compose) and set `API` to match.

## Lab (≈ 60 min)

| Time | Challenge |
|---|---|
| 0–10 | 1. First Dockerfile |
| 10–22 | 2. Fast, small, non-root |
| 22–30 | 3. Keys at run time |
| 30–37 | 4. Health check and graceful stop |
| 37–50 | 5. Agent + Postgres with Compose |
| 50–60 | Go further (optional) |

The outputs below are real (Linux x86_64, Docker 29.2.1). Your timings will differ; the order of magnitude should not.

---

### Challenge 1 — the first Dockerfile

**Goal.** Package the service as an image, run it as a container, and call it from your machine.

**Steps.**
1. Create `Dockerfile.naive`:
   ```dockerfile
   FROM python:3.12
   WORKDIR /app
   COPY . .
   RUN pip install uv && uv sync
   EXPOSE 8000
   CMD ["uv", "run", "fastapi", "run"]
   ```
2. Build the image and run a container from it:
   ```bash
   docker build -f Dockerfile.naive -t agent-api:naive .
   docker run -d --name naive --env-file .env -p 8000:8000 agent-api:naive
   ```
3. Call it and ask who runs the process:
   ```bash
   curl -s $API/health
   docker exec naive whoami
   docker rm -f naive
   ```
4. Run the same image with the **development** server and call it again:
   ```bash
   docker run -d --name devtest --env-file .env -p 8000:8000 agent-api:naive uv run fastapi dev
   curl -s $API/health
   docker rm -f devtest
   ```

**Check.**
```
{"status":"ok"}
root
curl: (56) Recv failure: Connection reset by peer        <- step 4
```

**Remember.** Inside a container `127.0.0.1` is the container itself: `fastapi dev` listens there, so the published
port reaches nobody. `fastapi run` listens on `0.0.0.0`. This image works, but it is 1.9 GB and runs as root.

---

### Challenge 2 — fast, small, non-root

**Goal.** Make the image rebuild in seconds after a code change, shrink it, and stop running as root.

**Steps.**
1. Read `Dockerfile` from top to bottom. Its three blocks: (1) install dependencies from `uv.lock`, (2) copy the code,
   (3) a fresh slim image that receives only `/app` and runs as user `app`.
2. Build it and check the user:
   ```bash
   docker build -t agent-api:0.3.0 .
   docker run --rm agent-api:0.3.0 whoami
   ```
3. Add one comment line at the end of `src/research_assistant/agent/agent.py`, rebuild and time it:
   ```bash
   time docker build --progress=plain -t agent-api:0.3.0 .
   ```
   Do the same with `-f Dockerfile.naive -t agent-api:naive`, then remove the comment line.

**Check.** `whoami` prints `app`. In the rebuild log, the dependency steps say `CACHED`:
```
#10 [build 4/7] COPY pyproject.toml uv.lock ./
#10 CACHED
real    0m8.607s
```

| | `Dockerfile.naive` | `Dockerfile` |
|---|---|---|
| Rebuild after a one-line code change | 155–182 s | 8.3–8.6 s |
| Image size (disk / compressed) | 1.9 GB / 486 MB | 441 MB / 94 MB |
| User | root | app |

![Dependencies before code](docs/images/cache_order.png)

**Remember.**
- **Dependencies before code**: copy `pyproject.toml` and `uv.lock`, install, then copy the code. A code edit reuses
  the dependency layer.
- **Small**: `python:3.12-slim` base, and a multi-stage build so uv and its cache stay out of the final image.
- **Pinned**: uv by version, the base image by digest, packages by `uv.lock` (`uv sync --locked`).
- **Non-root**: `USER app` limits what an attacker gets if the app is exploited.

**Apple Silicon (M1–M4).** Session 04 needs `linux/amd64` images. Try it now:
```bash
docker build --platform linux/amd64 -t agent-api:0.3.0-amd64 .
docker image inspect agent-api:0.3.0-amd64 --format '{{.Os}}/{{.Architecture}}'    # linux/amd64
```

---

### Challenge 3 — keys at run time

**Goal.** Run the image with your keys without putting them in the image, then see why a key inside an image is public.

**Steps.**
1. Run the image; the keys come from `.env` when the container starts:
   ```bash
   docker run -d --name agent-api --env-file .env -e APP_ENV=prod -p 8000:8000 agent-api:0.3.0
   curl -s $API/v1/info -H "$ALICE"
   ```
   Open http://localhost:8000/ui/, sign in with `alice-dev-token` and ask a question.
2. Check that the image itself holds no key:
   ```bash
   docker history --no-trunc agent-api:0.3.0 | grep -c API_KEY
   ```
3. Build a throw-away image with a **fake** key in `ENV` (the Dockerfile comes from the terminal, no file needed;
   never use a real key):
   ```bash
   docker build -t leak-demo --build-arg OPENAI_API_KEY=sk-FAKE-for-the-leak-demo-000 - <<'EOF'
   FROM python:3.12-slim
   ARG OPENAI_API_KEY
   ENV OPENAI_API_KEY=$OPENAI_API_KEY
   EOF
   docker image inspect leak-demo --format '{{json .Config.Env}}'
   docker rmi leak-demo
   ```

**Check.**
```
{"service":"research-assistant","version":"0.3.0","app_env":"prod","model":"openai:gpt-6-luna","prompt_sha256":"439f527b5660"}
0
WARN: SecretsUsedInArgOrEnv: Do not use ARG or ENV instructions for sensitive data (ARG "OPENAI_API_KEY") (line 2)
[…,"OPENAI_API_KEY=sk-FAKE-for-the-leak-demo-000"]
```

**Remember.** Keys arrive at run time (`--env-file`). Anyone who can pull an image can read every `ENV` and every layer,
so a key that was ever in an image must be **revoked**. `.dockerignore` keeps `.env` out of `COPY . .`.
Keep the `agent-api` container running for Challenge 4.

---

### Challenge 4 — health check and graceful stop

**Goal.** See how Docker knows the service is alive, and make `docker stop` finish in under a second instead of 10.

**Steps.**
1. Look at the health status and the two health endpoints:
   ```bash
   docker ps --format '{{.Names}}  {{.Status}}'
   curl -s $API/health; echo; curl -s $API/ready
   ```
2. Stop it and time the stop (the `CMD` in `Dockerfile` is in exec form):
   ```bash
   time docker stop agent-api
   docker logs agent-api 2>&1 | tail -2
   docker rm agent-api
   ```
3. Run the same image with the command in **shell form** and stop it again:
   ```bash
   docker run -d --name shell-form --env-file .env agent-api:0.3.0 sh -c "fastapi run"
   time docker stop shell-form
   docker inspect shell-form --format '{{.State.ExitCode}}'
   docker rm shell-form
   ```

**Check.**
```
agent-api  Up 34 seconds (healthy)
{"status":"ok"}
{"status":"ready","checks":{"agent":"ok","sessions":"ok","accepting":"ok"}}
```
| `CMD` | Process 1 | `docker stop` | Exit code |
|---|---|---|---|
| exec form `["fastapi", "run"]` | fastapi | 0.51 s | 0, log ends with `Finished server process [1]` |
| shell form `sh -c "fastapi run"` | `/bin/sh` | 10.2 s | 137 (killed) |

**Remember.**
- `/health` = **liveness** (the process answers). `/ready` = **readiness** (it can serve a run now: agent loaded,
  database reachable, not shutting down). The `HEALTHCHECK` calls `/health`, because restarting the app does not fix
  a database that is down.
- Docker only *shows* `(unhealthy)`; it does not restart the container.
- `docker stop` sends SIGTERM, waits 10 s, then SIGKILL. A shell does not pass SIGTERM on, so always write `CMD` in
  exec form.

---

### Challenge 5 — the agent and Postgres with Docker Compose

**Goal.** Run the agent and Postgres together with one command, and keep sessions across a restart.

**Steps.**
1. Read `compose.yaml` (comments explain each part), then start both services:
   ```bash
   docker compose up -d --build
   docker compose ps --format 'table {{.Service}}\t{{.Status}}'
   ```
2. Create a session and stream one run:
   ```bash
   SID=$(curl -s -X POST $API/v1/sessions -H "$ALICE" | uv run python -c "import sys,json;print(json.load(sys.stdin)['session_id'])")
   curl -N -X POST $API/v1/sessions/$SID/runs -H "$ALICE" -H "Content-Type: application/json" \
     -d '{"message": "What is 12000 / 2.5? Use the calculator."}'
   ```
3. Delete the containers, start again, read the session:
   ```bash
   docker compose down && docker compose up -d
   curl -s $API/v1/sessions/$SID -H "$ALICE"
   ```
4. **Break it.** In `compose.yaml` change `DB_HOST: postgres` to `DB_HOST: localhost`, run `docker compose up -d`, read
   `docker compose logs agent-api`, then change it back and `docker compose up -d`.
5. **Break it again.** `docker compose down -v && docker compose up -d`, then read the old session.

**Check.**
```
SERVICE     STATUS
agent-api   Up 15 seconds (healthy)
postgres    Up 20 seconds (healthy)

event: done
data: {"status": "completed", "answer": "- 12000 ÷ 2.5 = **4,800**. …", "seconds": 7.5, "model_calls": 3, …}
```
- Step 3: the session and both messages are still there (and `bob-dev-token` still gets 404 for it).
- Step 4: `agent-api  Exited (3)` with
  ```
  psycopg_pool.PoolTimeout: pool initialization incomplete after 10 sec
  ERROR:    Application startup failed. Exiting.
  ```
- Step 5: `{"title":"Not Found","status":404,"detail":"Session … not found"}`.

**Remember.**
- Inside a container `localhost` is the container itself; services find each other by **service name**.
- `depends_on: condition: service_healthy` starts the agent only after `pg_isready` succeeds.
- Data lives in the named volume `pgdata`: `down` keeps it, `down -v` deletes it.
- Compose fits development, automated tests and a single server. On Kubernetes or a managed container platform the
  same image runs without `compose.yaml`.

Clean up: `docker compose down`.

---

## Production checklist

What the lab added to the service, and where it lives:

| Rule | Where |
|---|---|
| Dependencies installed before the code is copied | `Dockerfile` block 1 |
| Slim base image, multi-stage build | `Dockerfile` `FROM … AS build`, `FROM … AS runtime` |
| uv, base image and packages pinned | `uv:0.13.6`, `@sha256:…`, `uv sync --locked` |
| Runs as a normal user | `Dockerfile` `USER app` |
| No key in the image | `.dockerignore` (`.env`), keys via `--env-file` / `env_file` |
| Listens on `0.0.0.0` | `CMD ["fastapi", "run"]` |
| Liveness health check | `Dockerfile` `HEALTHCHECK` → `/health` |
| Graceful stop | `CMD` in exec form; lifespan closes the database pool |
| Database found by service name, started first | `compose.yaml` `DB_HOST: postgres`, `service_healthy` |
| Sessions survive restarts | `CHECKPOINTER: postgres`, named volume `pgdata` |

## Go further (optional)

- **What `.dockerignore` keeps out.** Rename `.dockerignore`, build, list `/app`, rename it back:
  ```bash
  mv .dockerignore dockerignore.off && docker build -t ctx-test . && mv dockerignore.off .dockerignore
  docker run --rm --entrypoint ls ctx-test -a /app
  docker rmi ctx-test
  ```
  The build context grows to 161 MB and `/app` now holds `.env`, `.env.db` and your virtual environment.
- **What the writable layer holds.** With a container running: `docker exec agent-api sh -c 'echo hi > /tmp/report.txt'`,
  then `docker diff agent-api` → `C /tmp` and `A /tmp/report.txt` (C = changed, A = added). The image is untouched;
  remove the container and the file is gone.
- **`/ready` without the database.** With Compose running: `docker compose stop postgres`, then `curl -i $API/ready` →
  `503` with `"database":"unreachable"`, while `/health` stays `200`. `docker compose start postgres` and `/ready`
  returns 200.
- **`docker compose watch`.** Run `docker compose watch` and edit `src/research_assistant/api/routers/health.py`:
  `Syncing service "agent-api" after 2 changes were detected`, then `service(s) ["agent-api"] restarted`.

## Tests

`uv run pytest -q` → `24 passed`. `tests/test_docker_files.py` checks the Docker files: exec-form `CMD`, `USER app`,
`.env` in `.dockerignore`, `DB_HOST: postgres` and `service_healthy` in `compose.yaml`.

## Troubleshooting

- `address already in use` on port 8000: publish another host port (`-p 8003:8000`, or `API_PORT=8003` for Compose).
- `curl: (56) Recv failure: Connection reset by peer`: the server listens on 127.0.0.1 (`fastapi dev`); use `fastapi run`.
- `docker stop` takes 10 s and exits with 137: the `CMD` is in shell form; use `["fastapi", "run"]`.
- `PoolTimeout … port 5432 … refused`: `DB_HOST` is `localhost`; use `postgres`.
- `SecretsUsedInArgOrEnv` while building: a key is passed with `ARG`/`ENV`; pass it at run time.
- `Invalid settings` at start-up: `.env` is missing or a key is empty; `docker run` needs `--env-file .env`.
- Windows PowerShell: use `curl.exe`, and `$env:API="http://localhost:8000"`. The `<<'EOF'` in Challenge 3 is bash;
  in PowerShell put the three lines in a file `Dockerfile.leak` and build with `-f Dockerfile.leak`.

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
