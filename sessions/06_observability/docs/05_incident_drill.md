# Challenge 5 · Incident drill

> ⏱ 15 min + 5 min live-code · [← back to the README](../README.md)

Three teams, three incidents. Users complain, but every request returned HTTP 200. Find the cause with the dashboard,
the logs and the traces only: **do not open `agent/incidents.py`**.

## Start your incident

```bash
INCIDENT=1 docker compose up -d agent-api        # 1, 2 or 3: the number of your team
uv run python examples/send_traffic.py --repeat 2
uv run python examples/send_traffic.py --repeat 2
```

PowerShell: `$env:INCIDENT="1"; docker compose up -d agent-api`.

The panels cover 5 minutes. Coming from another incident, wait 5 minutes or the old numbers are still in them.

## Work in this order

1. **Dashboard**: which panel left its normal value (Challenge 3)? Which panels did not move?
2. **One bad run**: take its `request_id` from the traffic output, find its log lines and its `trace_id`.
3. **Trace**: which step is different from a good run of the same question? Open its input and output.
4. **Report**, three lines: symptom, evidence (a `trace_id`), cause. Then: what would you do in the first five minutes?

## End the drill

```bash
INCIDENT=0 docker compose up -d agent-api
```

<details><summary>What the instructor expects (after the drill)</summary>

| | Symptom | Panel that moved | Evidence | Cause | First action |
|---|---|---|---|---|---|
| 1 | answers without sources | tool calls that failed; the alert fires | `tool.failed`, `web_search -> error PermissionError`; the trace shows `invalid API key` | the search key was rotated | put the new key in the secret, new revision |
| 2 | slow answers | run duration and tool duration p95 | `web_search` takes 6.6 s of a 9.0 s run; no error anywhere | the provider is slow | a timeout, a cache or another provider |
| 3 | "the pages do not state a number", slow and expensive | model calls per run, tokens, cost; tool failures stay at 0 % | `web_search` results with an empty `content`, the agent searches again and again | the provider changed its response | check the result in the tool: an empty result is an error |

Incident 3 is the reason for the last question of the drill: which signal was missing? The tool did not fail, so no error
rate can show it. A metric "searches without content", or an evaluator on the answers, would.
</details>
