# Challenge 4 — health check and graceful stop (≈ 7 min)

**You learn:** the difference between liveness (`/health`) and readiness (`/ready`), how Docker checks health, and why
`docker stop` can take 10 seconds.

## Read the files first

| File | Lines | What to notice |
|---|---|---|
| `src/research_assistant/api/routers/health.py` | `/health` | always `{"status":"ok"}`: the process answers |
| same file | `/ready` | checks agent loaded, sessions store, not shutting down, and (with Postgres) `SELECT 1` → 503 if any fails |
| `Dockerfile` | 29–30 | `HEALTHCHECK` calls `/health` every 30 s with Python (the slim image has no curl) |
| `Dockerfile` | 32 | `CMD ["fastapi", "run"]` in **exec form**: `fastapi` is process 1 |
| `src/research_assistant/api/main.py` | `lifespan` | on shutdown: `accepting = False`, then the database pool closes |

## Do it

1. Look at the health status and the two endpoints:
   ```bash
   docker ps --format '{{.Names}}  {{.Status}}'
   curl -s $API/health; echo; curl -s $API/ready
   ```
2. Stop it and time the stop:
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

## Check

```text
agent-api  Up 22 seconds (healthy)        <- (health: starting) during the first seconds
{"status":"ok"}
{"status":"ready","checks":{"agent":"ok","sessions":"ok","accepting":"ok"}}
```
| `CMD` | Process 1 | `docker stop` | Exit code |
|---|---|---|---|
| exec form `["fastapi", "run"]` | fastapi | 0.49 s | 0, log ends with `Finished server process [1]` |
| shell form `sh -c "fastapi run"` | `/bin/sh` | 10.2 s | 137 (killed) |

## Why

- **Liveness** asks "is the process stuck?"; the fix is a restart. **Readiness** asks "can it serve a request now?";
  the fix is to wait and send no traffic. The `HEALTHCHECK` uses `/health`, because restarting the app does not fix a
  database that is down.
- Docker only *shows* `(healthy)` / `(unhealthy)`; it does not restart the container. Platforms (Kubernetes, Cloud
  services) act on these checks.
- `docker stop` sends **SIGTERM**, waits 10 s, then **SIGKILL**. A shell as process 1 does not pass SIGTERM on, so the
  app never hears it and is killed mid-request. Always write `CMD` in exec form.

**Next:** [Challenge 5 — the agent and Postgres with Compose](05_compose_postgres.md)
