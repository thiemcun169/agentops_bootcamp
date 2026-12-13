# Session 08 — Optimizing Cost and Latency

The Session 07 service is traced in Langfuse. Today Langfuse becomes the one place where you see **what a run costs
and where its time goes**: model calls **and** paid tool calls. You find the bottleneck on the traces (alone, then
with a coding agent reading Langfuse), change one setting, prove the change with a **Langfuse experiment**, and put
an **AI gateway** (LiteLLM) between the agent and OpenAI.

## What you do and what you learn

| # | You do | You learn | Rule to keep for production |
|---|---|---|---|
| [1](docs/01_cost_in_langfuse.md) | Price the search API in Langfuse, run one question, read its trace | A run's cost = model calls + paid tool calls; Langfuse prices any call recorded with usage | Every paid call is an observation with usage; prices live in Langfuse, not in code |
| [2](docs/02_find_the_bottleneck.md) | Find the slowest and the fastest run of one question, compare them; ask Claude through the Langfuse MCP server | Five steps from a slow run to one hypothesis | Read the timeline before changing anything |
| [3](docs/03_experiments.md) | Run the Session 07 dataset as one experiment per setting; compare in Langfuse and with the Metrics API | Change one thing, measure p50/p95, cost and the checks | A change ships only if cost or latency drops and the checks still pass |
| [4](docs/04_gateway.md) | Run LiteLLM, add models, fallbacks and a limited key in its UI, run the agent through it | Rate limit, budget, fallback, one place for keys | The app holds a virtual key with limits, never the provider key |

## The files that matter today

| File | Part | What it is |
|---|---|---|
| `src/research_assistant/agent/tools.py` | 1 | `web_search` records each Tavily call as a `tavily-search` observation with its credits |
| `src/research_assistant/agent/agent.py`, `core/config.py` | 3 | The levers as settings: `REASONING_EFFORT`, `MAX_SEARCHES`, `SEARCH_CONTENT_CHARS`, `OPENAI_BASE_URL` |
| `evals/experiment.py` | 3 | One experiment run on the Session 07 dataset with live tools; the run name is the variant |
| `evals/compare.py` | 3 | Pulls p50/p95 latency and cost per run from the Langfuse Metrics API |
| `compose.yaml`, `gateway/litellm.yaml` | 4 | The `gateway` service (profile `gateway`), pinned by version and digest |
| `.env.example` | all | One `.env`: the Session 07 keys + `LITELLM_MASTER_KEY`, `LITELLM_SALT_KEY` |

Everything else is the Session 07 service. **This folder is the answer key**: you work in your own repository from
Session 07 and compare with this folder after each part.

## Follow the lab

| Step | Page | Time |
|---|---|---|
| 0 | [Setup](docs/00_setup.md) | before class |
| 1 | [Cost of a run in Langfuse](docs/01_cost_in_langfuse.md) | 0–12 |
| 2 | [Find the bottleneck on the trace](docs/02_find_the_bottleneck.md) · [with Claude and the Langfuse MCP server](docs/ai_assistant.md) | 12–30 |
| 3 | [One lever, one experiment](docs/03_experiments.md) | 30–55 |
| 4 | [The AI gateway](docs/04_gateway.md) | 55–75 |
| + | [Troubleshooting](docs/troubleshooting.md) | — |

Outputs in the pages are real (Linux x86_64, Docker 29.2.1, Langfuse Cloud US). Latency changes from
run to run: compare variants measured in the same session.

## Take it to your own agent

| Pattern | From | What to copy |
|---|---|---|
| Price a paid API in Langfuse | Part 1 | wrap the call in `start_as_current_observation(as_type="generation", model=…)` with `usage_details`; add a model definition with the price |
| Measure a change | Part 3 | `dataset.run_experiment(run_name=<variant>, task=…, evaluators=…)` with your dataset and checks |
| Pull numbers | Part 3 | Metrics API: `latency` p50/p95 and `totalCost` sum, grouped by observation name, filtered by tag |
| Let a coding agent read your traces | Part 2 | `claude mcp add … /api/public/mcp` with a project key |
| Gateway | Part 4 | LiteLLM with a database, a virtual key per app, the image pinned by digest |
