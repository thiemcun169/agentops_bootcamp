# Go further (optional, ≈ 10 min)

Four short experiments that show the mechanisms from the slides.

**1. What `.dockerignore` keeps out.** Turn it off, build, list `/app`, turn it back on:
```bash
mv .dockerignore dockerignore.off && docker build -t ctx-test . && mv dockerignore.off .dockerignore
docker run --rm --entrypoint ls ctx-test -a /app
docker rmi ctx-test
```
The build context grows to 161 MB and `/app` now holds `.env` and your virtual environment.

**2. What the writable layer holds.** With the Compose stack running:
```bash
docker compose exec agent-api sh -c 'echo hi > /tmp/report.txt'
docker diff $(docker compose ps -q agent-api)
```
Among the lines: `C /tmp` and `A /tmp/report.txt` (C = changed, A = added). You also see
`C /app/src/…/__pycache__/agent.cpython-312.pyc`: Python wrote it at start-up, into the same writable layer. The image
is untouched; `docker compose down` and all of it is gone.

**3. `/ready` without the database.**
```bash
docker compose stop postgres
curl -i $API/ready          # 503, "database":"unreachable"
curl -i $API/health         # still 200: the process is alive
docker compose start postgres
```

**4. `docker compose watch`.** Run `docker compose watch` and edit `src/research_assistant/api/routers/health.py`:
`Syncing service "agent-api" after 2 changes were detected`, then `service(s) ["agent-api"] restarted`.
