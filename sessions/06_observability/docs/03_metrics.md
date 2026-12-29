# Challenge 3 · From a number to a trace

> ⏱ 10 min + 5 min live-code · [← back to the README](../README.md)

## 3.1 Fill the dashboard

```bash
uv run python examples/send_traffic.py --repeat 3
uv run python examples/send_traffic.py --repeat 2      # a rate needs at least two exports, 10 s apart
```

<http://localhost:3000> → **Dashboards → Research assistant**.

## 3.2 Read it from top to bottom

| Row | Question | Normal values in our run |
|---|---|---|
| 1 | Is it working? | 0 % of runs failed, 0 % of tool calls failed |
| 2 | What does the user feel? | run duration p50 3.8 s, p95 4.9 s |
| 3 | Why? | `web_search` p95 2.1 s, 2.2 model calls per run |
| 4 | What changed? | tokens per minute, runs by prompt version |
| 5 | What exactly? | warnings and errors from the log |

The panels are PromQL. p95 of the run duration, for example:

```promql
histogram_quantile(0.95, sum by (le) (rate(gen_ai_invoke_agent_duration_seconds_bucket[5m])))
```

Percentiles are estimated from histogram buckets: p95 = 4.9 s means "inside the 2.5 to 5 s bucket", not an exact value.

## 3.3 The alert

**Alerting → Alert rules → Tool calls are failing**: more than 20 % of the tool calls failed, for 2 minutes. It is a file,
[`observability/alerts.yaml`](../observability/alerts.yaml), reviewed like code. You will see it fire in Challenge 5.

## Your turn

1. Find the slowest run. In **Explore → Tempo**: `{ name = "agent-run" && duration > 5s }`. What made it slow?
2. Describe the state of the service in one sentence with three numbers.
3. Someone proposes `user_id` as a metric attribute, to see the cost per user. What happens with 20,000 users? Where
   do you get that number instead?

<details><summary>Answer to 3</summary>

Every attribute value is a new time series, and a histogram multiplies it by its buckets. Cost per user is a question
for Langfuse (each trace has the user) or for the log (`run.completed` has `user_id` and `cost_usd`).
</details>
