# Challenge 5 — the agent and Postgres with Docker Compose (≈ 13 min)

**You learn:** why conversations disappear when a container is recreated, and how Compose runs two services that find
each other by name, start in the right order and keep data in a volume.

## Read the files first

Copy the Compose file from the answer key: `cp $LAB/compose.yaml .`

| File | Lines | What to notice |
|---|---|---|
| `compose.yaml` | 4–16 | `agent-api` builds from `Dockerfile`; keys from `env_file: .env`; `DB_HOST: postgres`; waits for `service_healthy` |
| `compose.yaml` | 27–39 | `postgres:18` gets only its password (`${POSTGRES_PASSWORD}` from `.env`), not the model keys; healthcheck `pg_isready` |
| `compose.yaml` | 41–42 | the named volume `pgdata` lives outside any container |
| `src/research_assistant/api/main.py` | 42–53 | `CHECKPOINTER=postgres` → `AsyncPostgresSaver` on a connection pool; otherwise `InMemorySaver` (lost on restart) |

## Do it

1. Start both services (ran Compose in this folder before with another password? `docker compose down -v` first):
   ```bash
   docker compose up -d --build
   sleep 20        # Postgres first, then the agent; wait until both say (healthy)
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
   `docker compose logs agent-api`. Change it back and `docker compose up -d`.
5. **Break it again.** `docker compose down -v && docker compose up -d`, then read the old session.

## Check

```text
SERVICE     STATUS
agent-api   Up 15 seconds (healthy)
postgres    Up 20 seconds (healthy)

event: done
data: {"status": "completed", "answer": "- 12,000 ÷ 2.5 = **4,800**.", "seconds": 3.8, "model_calls": 2, …}
```
- Step 3: the session and both messages are still there (`bob-dev-token` still gets 404 for it).
- Step 4: `agent-api  Exited (3)` with
  ```text
  psycopg_pool.PoolTimeout: pool initialization incomplete after 10 sec
  ERROR:    Application startup failed. Exiting.
  ```
- Step 5: `{"title":"Not Found","status":404,"detail":"Session … not found"}`.

## Why

- Inside a container `localhost` is the container itself. Compose puts the services on one network where each
  **service name** is a hostname, so the agent reaches `postgres:5432`.
- Each service gets only what it needs: the agent the keys and the password, Postgres only the password.
- `depends_on: condition: service_healthy` starts the agent only after `pg_isready` succeeds.
- The data lives in the volume `pgdata`, not in a container's writable layer: `down` keeps it, `down -v` deletes it.
- Compose fits development, automated tests and a single server. On Kubernetes or a managed container platform the
  same image runs without `compose.yaml`.

## Finish

```bash
docker compose down
uv run pytest -q        # all tests pass now
git add -A && git commit -m "Run the service in Docker with Postgres"
```
`.env` is in `.gitignore`: check with `git status` that they are not committed.

**Optional:** [Go further](06_go_further.md) · Problems: [Troubleshooting](troubleshooting.md)
