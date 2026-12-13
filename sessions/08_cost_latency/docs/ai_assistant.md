# Let a coding agent read your traces

Langfuse runs an **MCP server** for every project: a coding agent (Claude Code, Cursor, Codex…) can query traces,
observations, experiments and metrics, then propose a fix in your code. You stay the one who decides: it reads the
same data you read in Part 2, faster.

## 1. Connect (once per repository)

A project API key (Langfuse → Settings → API Keys). The secret key goes in your local Claude config, **never** in a
file of the repository:
```bash
set -a && source .env && set +a
claude mcp add --transport http langfuse "$LANGFUSE_BASE_URL/api/public/mcp" \
  --header "Authorization: Bearer $LANGFUSE_SECRET_KEY"
claude mcp list
```
```
Added HTTP MCP server langfuse with URL: https://us.cloud.langfuse.com/api/public/mcp to local config
langfuse: https://us.cloud.langfuse.com/api/public/mcp (HTTP) - ✔ Connected
```
Other clients: the same URL (EU `https://cloud.langfuse.com/api/public/mcp`) with the `Authorization: Bearer` header.
Docs: <https://langfuse.com/docs/api-and-data-platform/features/mcp-server>. Without MCP, the Langfuse CLI
(`npx @langfuse/cli api <resource> <action>`) and its agent skill do the same from a shell.

> [!WARNING]
> The server exposes 109 tools; 58 are marked read-only (`readOnlyHint`). The others write: create scores, delete
> datasets, move prompt labels. For analysis, allow only reads (`listObservations`, `getObservation`,
> `queryMetrics`, `getMetricsSchema`, `listExperiments`, `listExperimentItems`, `listDatasetRunItems`, `listScores`)
> and approve anything else by hand.

## 2. Prompts

**Find the bottleneck of an experiment run**
> In Langfuse, the experiment run `baseline-repeat` of dataset `research-assistant-cases` tags every case trace with
> its run name; each case is the observation `experiment-item-task`, model calls are `ChatOpenAI`, searches are
> `tavily-search`. Find the slowest case and a fast case of a similar question. Compare model calls, searches, input
> tokens and latency of each model call, cost. Say where the time and the money go and the most likely cause.
> Propose at most 2 changes, each with the metric it should move. Read only.

**Compare two runs**
> Compare experiment runs `baseline` and `effort-low`: p50/p95 latency of `experiment-item-task`, cost per run of
> `ChatOpenAI` and of `tavily-search`, and the scores. Use queryMetrics. Is the difference larger than between
> `baseline` and `baseline-repeat`?

**From a production complaint**
> User `alice` says the assistant was slow this morning. Find her `agent-run` traces of the last 6 hours, the slowest
> one, and what it waited on.

## 3. What came back (the first prompt)

Tool calls: `queryMetrics` (max latency of `experiment-item-task` per trace, tag `baseline-repeat`) → `listObservations`
on the two slowest traces and on a 5 s trace. Same finding as [Part 2.2](02_find_the_bottleneck.md): one stalled
model call (60–70 s for ~65 tokens), the money in the searches. It proposed (1) a client timeout of ~15 s with
retries (p95 should fall, p50 not move), tested in [Part 3](03_experiments.md), and (2) the gateway with a fallback
deployment ([Part 4](04_gateway.md)).
