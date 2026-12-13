# Step 0 · Setup

> ⏱ before class · [← back to the README](../README.md)

You need your repository of Session 07, merged: the service traced in Langfuse, the prompt `research-assistant`
(label `production`), the dataset `research-assistant-cases`, and the gate `regression` required on `main`.

1. **Bring the Session 08 code** on a new branch. Only these files change; your `evals/approved-baseline.json` and
   the Session 07 scripts stay as they are:
   ```bash
   cd <your-repo> && git switch main && git pull && git switch -c cost-latency
   LAB=<path-to>/agentops_bootcamp/sessions/08_cost_latency      # this folder, the answer key
   cp -r $LAB/src $LAB/tests $LAB/gateway $LAB/compose.yaml $LAB/.dockerignore $LAB/pyproject.toml $LAB/uv.lock \
         $LAB/.env.example .
   cp $LAB/evals/experiment.py $LAB/evals/compare.py evals/
   export UV_PROJECT_ENVIRONMENT=venvAO08 && uv sync --frozen
   uv run pytest -q                       # 34 passed (no key, no network)
   ```
2. **Two gateway keys** in `.env` (the one of Session 07). Compose stops with `set it in .env` while they are missing:
   ```bash
   echo "LITELLM_MASTER_KEY=sk-$(openssl rand -hex 24)" >> .env
   echo "LITELLM_SALT_KEY=sk-$(openssl rand -hex 24)" >> .env
   ```
3. **The gateway's database** in your existing Postgres volume (`gateway/initdb/` runs only on a new volume):
   ```bash
   docker compose up -d postgres
   docker compose exec postgres createdb -U agent litellm     # "already exists" is fine
   ```
4. **Search credits.** One experiment run = 17 questions ≈ 50 Tavily credits; the free plan has 1 000 a month:
   ```bash
   set -a && source .env && set +a
   curl -s https://api.tavily.com/usage -H "Authorization: Bearer $TAVILY_API_KEY"   # "plan_usage": 47, "plan_limit": 1000
   ```
5. Pull the gateway image (≈ 1 GB): `docker compose --profile gateway pull gateway`.
6. Optional, for Part 2: [Claude Code](https://docs.claude.com/en/docs/claude-code) or another coding agent that
   speaks MCP.

At the end of Part 3 you commit, push the branch and open a pull request with your decision and its numbers. It
changes `src/`, so the Session 07 gate `regression` runs on it: the levers keep the Session 07 behaviour by default,
so it must stay green.
