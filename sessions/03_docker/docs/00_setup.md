# 0 — Setup (before class, ≈ 20 min)

You install Docker, prepare your repository and check that the tests run. Do this at home: the first image pull takes
minutes.

## 1. Install Docker

Docker Desktop is free for personal use, education and small businesses. It needs ≥ 8 GB RAM on Windows (4 GB on
macOS); keep ≈ 10 GB of disk free for images.

| Your machine | Install | Steps |
|---|---|---|
| **Windows 10/11** (64-bit) | Docker Desktop + WSL 2 | 1. PowerShell as admin: `wsl --install`, restart. 2. Download Docker Desktop from [the install page](https://docs.docker.com/desktop/setup/install/windows-install/), run it, keep **Use WSL 2**. 3. Open Docker Desktop and accept the terms (it does not start by itself). |
| **macOS** | Docker Desktop | Download the build for your chip (Apple menu → About This Mac: **Apple silicon** or **Intel**) from [the install page](https://docs.docker.com/desktop/setup/install/mac-install/), drag Docker into Applications, open it, accept the terms. |
| **Linux** (Ubuntu, Debian) | Docker Engine + Compose plugin | `curl -fsSL https://get.docker.com -o get-docker.sh && sudo sh get-docker.sh`, then `sudo usermod -aG docker $USER` and log out and in again ([post-install](https://docs.docker.com/engine/install/linux-postinstall/)). |

**Windows:** run every command of this lab in a **WSL** terminal (recommended) or **Git Bash**, not PowerShell or CMD.
In Git Bash, first run `export MSYS_NO_PATHCONV=1`, so container paths like `/app` are not rewritten.

Check it (Docker Desktop must be running, the whale icon is in the menu bar or tray):
```bash
docker --version && docker compose version
docker run --rm hello-world
```
```text
Docker version 29.2.1, build a5c7197
Docker Compose version v5.1.0
...
Hello from Docker!
```
Pull the base images used today:
```bash
docker pull python:3.12 && docker pull python:3.12-slim && docker pull postgres:18
```

## 2. Prepare your repository

You keep working in **your own repository** from Session 02. This session gives you new application code (sessions
stored in Postgres, `/ready` checks the database); copy it in. Writing that code is not today's goal; the Docker files
are.
```bash
cd <your-repo> && git switch -c docker
LAB=<path-to>/agentops_bootcamp/sessions/03_docker      # this folder, the answer key
cp -r $LAB/src $LAB/tests $LAB/pyproject.toml $LAB/uv.lock $LAB/.env.example .
```
Keep this terminal open: `$LAB` is used later.

## 3. One `.env` for all keys

Keep your `.env` from Session 02 (`OPENAI_API_KEY`, `TAVILY_API_KEY`) and add a database password for today:
```bash
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" >> .env
git check-ignore .env        # prints .env: it is never committed
```
`.env` is the only file with secrets. It stays on your laptop: not in git, not in the image (`.dockerignore`), not on
a server.

## 4. Run the tests

```bash
export UV_PROJECT_ENVIRONMENT=venvAO03 && uv sync --frozen
uv run pytest -q
```
```text
FAILED tests/test_docker_files.py::test_cmd_is_exec_form_and_runs_as_non_root
FAILED tests/test_docker_files.py::test_secrets_stay_out_of_the_build_context
FAILED tests/test_docker_files.py::test_compose_reaches_postgres_by_service_name
FAILED tests/test_docker_files.py::test_postgres_gets_only_its_password
4 failed, 23 passed
```
That is expected: these 4 tests look for `Dockerfile`, `.dockerignore` and `compose.yaml`, which you add today. Open
`tests/test_docker_files.py`: it is the list of production rules this lab teaches. All tests pass after Challenge 5.

## 5. Two shell variables used in every challenge

```bash
API=http://localhost:8000
ALICE="Authorization: Bearer alice-dev-token"
```
Port 8000 already taken? Publish another port (`-p 8003:8000`; for Compose `API_PORT=8003` in `.env`) and set `API`
to match.

**Next:** [Challenge 1 — the first Dockerfile](01_first_dockerfile.md)
