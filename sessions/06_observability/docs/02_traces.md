# Challenge 2 · One trace, two views

> ⏱ 12 min + 5 min live-code · [← back to the README](../README.md)

## 2.1 In Langfuse

**Tracing** → search for your `trace_id` (or open the newest `agent-run`). Look at:

- the root observation `agent-run`: the question in, the answer and the tools out;
- one generation per model call, with its tokens; one observation per tool call, with its arguments and result;
- the prompt version, the session and the metadata `request_id`: the id the user quoted.

## 2.2 In Grafana

<http://localhost:3000> → **Explore** → data source **Tempo** → query type **TraceQL** → paste the same `trace_id`.

```text
POST /v1/sessions/{session_id}/runs   5.42 s     ← only here: the HTTP request around the run
└ agent-run                           5.41 s
  ├ model                             1.04 s
  ├ web_search                        0.99 s
  ├ model                             1.49 s
  ├ calculate                         0.00 s
  └ model                             1.86 s
```

Then **Explore → Loki**: `{service_name="research-assistant"} | event="run.completed"`. Open a line and follow its
`trace_id` link: from the log to the trace without copying anything.

## 2.3 Why the ids match

[`core/telemetry.py`](../src/research_assistant/core/telemetry.py) creates **one** `TracerProvider`. It has two
exporters: OTLP to the Grafana stack, which gets every span, and Langfuse, which keeps only the agent's spans by default.
The log formatter reads the id of the active span.

> [!WARNING]
> Tempo receives the same span attributes as Langfuse, including the question and the answer. On a shared
> observability platform, remove them in the Collector or with a masking hook before they leave the service.

## Your turn

1. Which step took the longest? Which one used the most tokens? Are they the same?
2. Ask a follow-up in the UI (<http://localhost:8000>) in the same conversation, then open **Sessions** in Langfuse.
   What does the second trace contain that the first did not?
3. Send a request with your own trace id and find it in both tools:
   the header `traceparent: 00-<32 hex>-<16 hex>-00`. The last field says "not sampled". Is it traced? Why?

<details><summary>Answer to 3</summary>

Yes, because of `sampler=ALWAYS_ON`. Cloud Run sends this header and samples at most 0.1 requests per second per
instance; the default sampler follows the header, and most runs would be missing.
`test_a_request_the_platform_did_not_sample_is_still_traced` checks it.
</details>
