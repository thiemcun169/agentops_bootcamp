# Challenge 1 · Logs you can query

> ⏱ 10 min + 5 min live-code · [← back to the README](../README.md)

A user writes: "my answer was strange", and pastes the `request_id` shown by the app. Find everything about that run.

## 1.1 Create the prompt, start the stack

The service refuses to start without its prompt. Create version 1 (Challenge 4 explains versions and labels):

```bash
uv run python examples/prompt.py create examples/prompt_v1.txt --label production
docker compose up -d --build
```
```text
research-assistant: created v1, labels ['production']
```

## 1.2 Send traffic

```bash
uv run python examples/send_traffic.py
```
```text
HTTP 200    3.1 s  source     request_id=8ce471fefc48  research-assistant v1  How long does a heat pump last before it needs rep
HTTP 200    5.4 s  source     request_id=bf7cce100126  research-assistant v1  A heat pump costs 14,000 EUR and saves 1,300 EUR p
…
```

## 1.3 Follow one request

Take a `request_id` from your own output. `--no-log-prefix` leaves pure JSON; `jq` filters it by field.

```bash
docker compose logs agent-api --no-log-prefix | grep '^{' | \
  jq -c 'select(.request_id == "bf7cce100126") | {time, event, message, trace_id}'
```

No `jq`? `docker compose logs agent-api --no-log-prefix | grep bf7cce100126`.

The last line of the run (shortened):

```json
{"severity": "INFO", "message": "run completed in 5.4 s", "event": "run.completed", "request_id": "bf7cce100126",
 "run_id": "02e0e1b5", "trace_id": "fefb3a47860abf7f82c272b0376d1f8e", "prompt": "research-assistant v1",
 "seconds": 5.4, "model_calls": 3, "tools": ["web_search", "calculate"], "input_tokens": 2217, "output_tokens": 571,
 "cost_usd": 0.00051}
```

## Your turn

1. Compare `http.request` and `run.completed` of the same request. Why does HTTP report 200 after a few milliseconds?
2. List every run slower than 5 s: `jq -c 'select(.event == "run.completed" and .seconds > 5)'`.
3. Search the log for the text of your question. It is not there. Where is it, and why is that a better place?

<details><summary>Answers</summary>

1. The response is a stream: the status is sent with the first event, before the agent works. The HTTP latency
   measures the start of the stream, not the run.
3. In the trace. A log is read by many people and copied to many places; the trace store has its own access control
   and retention. The log keeps only `message_chars`.
</details>

**Keep the `trace_id`** of one run for the next challenge.
