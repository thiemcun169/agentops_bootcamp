# Part 3 · One lever, one experiment

> ⏱ ≈ 25 min · [← back to the README](../README.md)

A change is kept only if the numbers say so. Each variant runs the **Session 07 dataset** (`research-assistant-cases`)
once, with live tools, as a **Langfuse experiment run**: every case is a trace with its latency, its cost and the
Session 07 check scores. The numbers are then read in Langfuse, not computed from local files.

## 3.1 The levers are settings

| Setting | What it changes | Where in the trace |
|---|---|---|
| `REASONING_EFFORT=low` | fewer reasoning tokens, usually fewer rounds | `ChatOpenAI` usage: `output_reasoning` |
| `MAX_SEARCHES=1` | extra `web_search` calls are refused (`ToolCallLimitMiddleware`) | number of `tavily-search` |
| `SEARCH_CONTENT_CHARS=200` | shorter search results for the model | input tokens of the next `ChatOpenAI` |
| `MODEL_TIMEOUT_S=15` | a model call is abandoned after 15 s and retried (2 retries) | no `ChatOpenAI` longer than the timeout |
| `OPENAI_BASE_URL`, `OPENAI_API_KEY` | calls go through the gateway (Part 4) | same trace; spend also in the gateway |

## 3.2 Run the variants

```bash
uv run python evals/experiment.py baseline
REASONING_EFFORT=low uv run python evals/experiment.py effort-low
MAX_SEARCHES=1 uv run python evals/experiment.py max-searches-1
```
```
🧪 Experiment: session-08 effort-low
📋 Run name: effort-low
16 items
Average Scores: cites_sources 1.000 · at_most_3_bullets 1.000 · used_calculator 1.000 · searched_web 1.000 · case_passed 1.000
Run Evaluations: pass_rate 1.000 (16/16 cases passed)
```
`experiment.py` is the Session 07 gate without the replay: `dataset.run_experiment(run_name=<variant>, task=…,
evaluators=[*CHECKS, case_passed])`, every trace tagged with the run name, `max_concurrency=4` for every variant.

## 3.3 Compare in Langfuse

Datasets → `research-assistant-cases` → **Runs**: one row per variant with latency, cost and scores; select two runs →
**Compare** for the case-by-case view.

![experiment runs](images/L5_experiment_compare.png)

## 3.4 Pull the numbers (Metrics API)

`evals/compare.py` sends Metrics API queries (`latency` p50/p95 of `experiment-item-task`; `totalCost` sum and count
by observation name), filtered by the run's tag:
```bash
uv run python evals/compare.py baseline baseline-repeat effort-low max-searches-1 snippets-200 effort-low-timeout effort-low-gateway
```
```
                                baseline     baseline-repeat          effort-low      max-searches-1        snippets-200  effort-low-timeout  effort-low-gateway
runs                                  16                  17                  16                  16                  17                  17                  17
failed runs                            0                   0                   0                   0                   2                   1                   1
latency p50 (s)                     10.8                14.5                 9.8                 9.5                20.3                 7.1                 7.9
latency p95 (s)                     20.6                66.8                14.5                14.4                36.1                18.7                18.9
model calls / run                    3.8                 3.9                 3.5                 3.2                 5.7                 3.6                 3.5
searches / run                       3.4                 3.8                 1.9                 1.0                 5.6                 1.9                 2.1
model $ / run                    0.00058             0.00067             0.00034             0.00038             0.00073             0.00036             0.00036
search $ / run                     0.027              0.0306               0.015               0.008              0.0447              0.0155              0.0169
```
How to read it:
- **Noise first.** `baseline` and `baseline-repeat` have the same settings: p50 10.8 s vs 14.5 s, p95 20.6 s vs
  66.8 s. The p95 of `baseline-repeat` comes from two stalled model calls (Part 2). A latency gain smaller than this
  gap means nothing; tokens, calls, searches and cost move much less.
- **`effort-low`**: fewer searches (3.4 → 1.9) and a cheaper run ($0.0276 → $0.0153, model + search), p95 14.5 s,
  checks unchanged.
- **`max-searches-1`**: the cheapest run ($0.0084), same latency as `effort-low`.
- **`snippets-200`** is the counter-example: the model lacks the numbers, searches 5.6 times, and **2 of 17 runs stop
  at the recursion limit** (20 steps). Cutting the evidence costs more.
- **`effort-low-timeout`**: no model call waited longer than 4.2 s in this run, so the timeout was not tested by a
  real stall here; it bounds the worst case (15 s × 3 tries instead of 600 s).
- **The dataset grew to 17 cases** during the session (a production failure added in Session 07:
  `prod-1c9f1358`, "List the five largest EV battery makers…"). With `REASONING_EFFORT=low` it hit the recursion limit
  once in each of the last two runs; with the default effort it passed. Look at that case before shipping effort low.

## 3.5 Keep or drop

A variant ships when its cost or latency drops **more than the noise** and the checks still pass on every case,
including the newest ones. Write the decision and the numbers in the PR
(`git commit -am "…" && git push -u origin cost-latency && gh pr create`); `regression` must stay green. Here: `effort-low` + timeout, after fixing
the list question that now loops (a prompt rule for list questions, or `MAX_SEARCHES=3` as a cap).
