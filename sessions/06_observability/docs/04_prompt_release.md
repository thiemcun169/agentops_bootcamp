# Challenge 4 · Release a prompt, roll it back

> ⏱ 7 min + 5 min live-code · [← back to the README](../README.md)

The service asks Langfuse for the version that carries the label `production`. Versions never change; the label moves.

## 4.1 Release version 2

```bash
uv run python examples/prompt.py create examples/prompt_v2.txt      # no label: nobody uses it yet
uv run python examples/prompt.py promote 2
```
```text
research-assistant: created v2, labels none
research-assistant: production v1 -> v2
```

Wait a minute (the SDK caches the prompt for 60 s), then send traffic:

```bash
uv run python examples/send_traffic.py
```
```text
HTTP 200    1.6 s  NO SOURCE  request_id=3bc9de656e55  research-assistant v2  How long does a heat pump last b
HTTP 200    3.7 s  source     request_id=5c2b344f3abf  research-assistant v1  What share of new cars sold in N
HTTP 200    1.3 s  NO SOURCE  request_id=d9014df9d89d  research-assistant v2  How much does a home EV charger
```

The second line still ran v1: a stale prompt is served once while the new one is fetched in the background.

## 4.2 Is it better?

Look at the dashboard: v2 is faster, cheaper, and nothing failed. Now read two answers in Langfuse. The agent no longer
searches the web, and answers from memory without sources. **No system metric can tell you that.**

## 4.3 Roll back

```bash
uv run python examples/prompt.py promote 1
```

The same in the UI: **Prompts → research-assistant →** version 1 **→** label `production`.

## Your turn

1. Measure the time between `promote 1` and the first answer with v1.
2. In Langfuse, open **Prompts → research-assistant → Metrics** and compare the two versions.
3. What should have stopped v2 before it reached users? (Session 07 builds it.)
