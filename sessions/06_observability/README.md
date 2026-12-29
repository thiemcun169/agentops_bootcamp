# Session 06 — Observability for Agent Systems

## Goal

The Session 05 service answers users, but when an answer is wrong you cannot say why. Today every run leaves **logs,
metrics and a trace that share one `trace_id`**, the prompt moves to a registry with versions and labels, and you use
all of it to find the cause of three incidents in which every request returned HTTP 200.

```
                      ┌─► stdout, one JSON object per line ──► docker logs · Cloud Logging
agent-api ── run ─────┼─► OpenTelemetry (OTLP) ──► lgtm: Prometheus + Tempo + Loki ──► Grafana  localhost:3000
  one trace_id        └─► Langfuse: question, answer, model and tool calls, tokens, prompt version
```

## Folder

```
06_observability/
  src/research_assistant/
    core/logging.py          JSON lines; request_id, run_id, trace_id on every line
    core/telemetry.py        one TracerProvider and MeterProvider for the process, OTLP export
    core/metrics.py          runs, time to first token, model calls, tokens, cost, tools
    core/langfuse.py         the Langfuse client
    agent/agent.py           the prompt comes from Langfuse, by label, read for every run
    agent/tool_telemetry.py  one log line and one metric point per tool call, also when it fails
    agent/incidents.py       the answers of Challenge 5: do not open it before the drill
    api/routers/runs.py      one trace, one closing log line and one metric point per run
  observability/             Grafana dashboard and alert, loaded at start-up
  examples/                  send_traffic.py, prompt.py, prompt_v1.txt, prompt_v2.txt
  tests/test_observability.py  the signals, checked offline
  …                          everything else as in Session 05
```

## Changes from Session 05

| What | Why |
|---|---|
| `LOG_FORMAT=json`, `trace_id` on every line | filter by field instead of searching text; jump from a log line to its trace |
| Exactly one closing line per run: `run.completed`, `run.failed` or `run.cancelled` | counting runs is counting one event |
| A failed `web_search` raises `ToolException` | the model still reads the error as text, but the call is now marked as failed in the trace, the log and the metric |
| Prompt in Langfuse, label `production` (`prompts/system_prompt.md` is gone) | change or roll back the prompt within a minute, without a deploy |
| `sampler=ALWAYS_ON` | Cloud Run marks most requests "not sampled"; the default sampler would obey and drop their traces |
| Service `lgtm` in `compose.yaml` | Prometheus, Tempo, Loki and Grafana in one container, for development only |

## Lab (≈ 80 min, five challenges)

| ⏱ | Challenge | Guide |
|---|---|---|
| 0–15 | **1** · JSON logs: find one run from the id a user sends | [01 · Logs](docs/01_logs.md) |
| 15–32 | **2** · One trace, two views: Langfuse and Grafana | [02 · Traces](docs/02_traces.md) |
| 32–47 | **3** · Read the dashboard, from a number to a trace | [03 · Metrics](docs/03_metrics.md) |
| 47–59 | **4** · Release a prompt and roll it back | [04 · Prompt release](docs/04_prompt_release.md) |
| 59–79 | **5** · Incident drill: three causes, all HTTP 200 | [05 · Incident drill](docs/05_incident_drill.md) |
| optional | Cloud Run: JSON logs and Langfuse in production | [06 · Cloud Run](docs/06_cloud_run.md) |

## Before class

1. Docker is running (Session 03) and you have your OpenAI and Tavily keys. Pull the image once, it is large:
   `docker pull grafana/otel-lgtm:0.44.0`.
2. A free Langfuse Cloud account: <https://cloud.langfuse.com> (EU) or <https://us.cloud.langfuse.com> (US). Create an
   organization and a project, then **Settings → API Keys → Create new API key**. The secret key is shown once.
3. In this folder:
   ```bash
   export UV_PROJECT_ENVIRONMENT=venvAO06 && uv sync --frozen
   uv run ruff check .        # All checks passed!
   uv run pytest -q           # 57 passed (no key, no network)
   cp .env.example .env       # then fill in the keys, POSTGRES_PASSWORD and the Langfuse region
   ```
   PowerShell: `$env:UV_PROJECT_ENVIRONMENT="venvAO06"; uv sync --frozen`, then the same `uv run` commands.

> [!NOTE]
> The outputs in the guides come from the real service with a scripted model and canned search results, so that they
> are the same every time. With the real model your ids, times and token counts differ; the shape is the same.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Service exits: `Prompt not found: 'research-assistant' with label 'production'` | create prompt v1 (Challenge 2). The same error appears with the wrong region in `LANGFUSE_BASE_URL` or keys of another project |
| Langfuse is empty | keys missing in `.env`, or the wrong region; traces arrive a few seconds after the run |
| Grafana panels say *No data* | send traffic twice, at least 10 s apart: a rate needs two exports. Check the time range (last 30 min) |
| Grafana is empty although traffic ran | the service ran with `uv run fastapi dev`: `OTEL_EXPORTER_OTLP_ENDPOINT` is set by `compose.yaml` only |
| `port is already allocated` | set `GRAFANA_PORT` or `API_PORT` in `.env` |
| `HTTP 429` in `send_traffic.py` | the daily quota of the test user: raise `RUNS_PER_USER_PER_DAY` and `RUNS_PER_DAY` |
| Still the old prompt after `promote` | the SDK caches it for 60 s and refreshes it in the background: the first request after that may still use the old one |

## References

- OpenTelemetry: <https://opentelemetry.io/docs/concepts/signals/> · Python <https://opentelemetry.io/docs/languages/python/instrumentation/> ·
  GenAI conventions <https://github.com/open-telemetry/semantic-conventions-genai>
- Langfuse: tracing <https://langfuse.com/docs/observability/overview> · with an existing OpenTelemetry setup
  <https://langfuse.com/faq/all/existing-otel-setup> · prompt versions <https://langfuse.com/docs/prompt-management/features/prompt-version-control>
- Grafana stack in one image: <https://github.com/grafana/docker-otel-lgtm>
- Cloud Logging JSON fields: <https://docs.cloud.google.com/logging/docs/structured-logging>
- Monitoring distributed systems (SRE book): <https://sre.google/sre-book/monitoring-distributed-systems/>
