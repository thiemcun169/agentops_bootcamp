# Troubleshooting

> [← back to the README](../README.md)

| Symptom | Cause and fix |
|---|---|
| Service exits at start-up: `Prompt not found: 'research-assistant' with label 'production'` | no version carries the label: Setup step 3. Wrong `LANGFUSE_BASE_URL` region or keys of another project give the same error. |
| `send_traffic.py` prints `refused 429` | the test user's daily quota: raise `RUNS_PER_USER_PER_DAY` in `.env` (Setup step 2), `docker compose up -d` |
| No traces in Langfuse | keys missing in `.env` (tracing is off without them); or the region in `LANGFUSE_BASE_URL` is not your project's |
| Traces show environment `development` instead of `production` | the service was started with `uv run fastapi …`: use `docker compose up` (it sets production) or export `LANGFUSE_TRACING_ENVIRONMENT=production` |
| No scores on new runs | the rule filters `Environment = production` and `Is Root Observation`; check the run matches. Scores appear about a minute after the run. |
| Judge evaluator **paused**: `LLM_CONNECTION_MISSING` | the evaluator was created before the LLM connection: add the connection (Setup step 4), then recreate the evaluator |
| The judge scores everything false | `Map variables to data` points at the whole output instead of `$.answer` |
| `403 … llmApiKeys:create` when scripting the setup | the `agentops-lab` key has the Developer role; do that step in the UI as Owner |
| `409 Dataset item id … already exists in another dataset` | item ids are unique per project, across datasets (and deleted items keep their id): use a new id |
| `gate.py`: `evaluators.py changed (… -> …)` | you changed a check: run `gate.py --approve`, review it, commit the baseline in the same PR |
| `Item N failed: Recursion limit of 20 reached` | the agent kept searching; the case counts as failed (a known failure if the baseline has it) |
| CI: `Item N failed: Error code: 401 - Your API key has expired` | the repository secret `OPENAI_API_KEY` is old: update it, **Re-run jobs** |
| CI: `No secrets for this run (fork PR?)` | PRs from forks get no secrets: push the branch to the repository itself |
| CI check `regression` missing from the branch rule list | it appears after the workflow has run once: open a PR first |
| Baseline PR: `Review required` | the branch rule requires approvals: untick **Require approvals** (Part 4.1) |
| `prompt-release` waits | the `production` environment needs your approval: **Review deployments** |
| `prompt-release` not in **Actions → Run workflow** | a manual workflow appears only once its file is on the default branch |
| `prompt-release`: `Branch "x" is not allowed to deploy to production` | the environment allows protected branches only: run the workflow from `main` |
| `prompt-release`: `version must be a number` | type the Langfuse version number (`5`), not `v5` |
| `/v1/info` or the first runs still show the old version after a release | the SDK cache (60 s) is stale-while-revalidate: the first request after it expired gets the old version and starts the refresh; ask again a few seconds later |
| `RegressionError` on cases you did not touch | run-to-run variance: read both traces; if the baseline passed by luck, approve a new baseline after review |
