# Troubleshooting

| You see | Cause | Fix |
|---|---|---|
| `Cannot connect to the Docker daemon` / `error during connect` | Docker is not running | Open Docker Desktop and wait for *Engine running*; Linux: `sudo systemctl start docker` |
| `permission denied … /var/run/docker.sock` (Linux) | not in the `docker` group | `sudo usermod -aG docker $USER`, log out and in |
| `WSL 2 installation is incomplete`, `Virtualization support not detected` (Windows) | WSL or virtualization off | `wsl --update`; turn on Intel VT-x / AMD-V in the BIOS |
| A command fails in PowerShell or CMD (`grep`, `time`, `<<'EOF'`, `$API`) | the lab uses bash | Use a WSL terminal (or Git Bash) |
| Git Bash: a path like `/app` becomes `C:/Program Files/Git/app` | Git Bash rewrites arguments that start with `/` | `export MSYS_NO_PATHCONV=1` in that terminal, or use WSL |
| `address already in use` on port 8000 | another program uses 8000 | `-p 8003:8000`, or `API_PORT=8003` in `.env` for Compose; set `API` to match |
| `curl: (56) Recv failure: Connection reset by peer` | server listens on 127.0.0.1 (`fastapi dev`) | Use `fastapi run` (0.0.0.0) |
| `docker stop` takes 10 s, exit code 137 | `CMD` in shell form | `CMD ["fastapi", "run"]` |
| `Invalid settings` at start-up | `.env` missing or a key empty | Fill `.env`; `docker run` needs `--env-file .env` |
| `required variable POSTGRES_PASSWORD is missing a value` | `.env` has no `POSTGRES_PASSWORD` | Add `POSTGRES_PASSWORD=…` to `.env` (Setup step 3) |
| agent-api exits with `PoolTimeout: pool initialization incomplete` | it cannot reach or log in to Postgres. Read `docker compose logs postgres`: | see the next two rows |
| … the postgres log is quiet | `DB_HOST` is `localhost` | `DB_HOST: postgres` (the service name) |
| … the postgres log shows `FATAL: password authentication failed for user "agent"` | `pgdata` was created with another password (Postgres reads `POSTGRES_PASSWORD` only on an empty volume) | `docker compose down -v`, then `up` |
| `SecretsUsedInArgOrEnv` while building | a key passed with `ARG` / `ENV` | Pass keys at run time (`--env-file`), never at build time |
| `cp: cannot stat '/src'` | `$LAB` is not set in this terminal | Set `LAB=…/sessions/03_docker` again (Setup step 2) |
