# Part 2 — Triage: review queue and dataset (≈ 12 min)

> [← back to the README](../README.md)

**You learn:** the daily routine that turns online scores into tests: find the runs scored false, have a person read
them, and keep each real failure as a dataset case linked to its trace.

## Read the files first

| File | Where | What to notice |
|---|---|---|
| `evals/review_queue.py` | all | runs scored false (or ERROR) + a random sample of passed runs → queue `daily-review` |
| `evals/cases.jsonl` | any line | `expected` holds criteria (`must_search`, `must_cite`, `must_calculate`), not a reference answer |
| `evals/upload_dataset.py` | `create_dataset_item` | each case stores the search results of its question (`metadata.search_results`) |
| `evals/add_from_trace.py` | `create_dataset_item` | the item keeps `source_trace_id`: from a failing case back to the production run |

## Do it

### 2.1 Find the runs scored false

**Tracing → Observations**, filters **Environment = production**, **Name = agent-run**, **Scores: cites_sources =
false**:

![failing runs](images/T02_filter_false_scores.png)

1. One run of 30: the answer about EV battery makers.
2. Open it: the answer ends with `**Source:** https://www.cnevpost.com/…`. The content is right; the app's
   "Sources" line is missing, so the links are not shown.

Your runs are not the instructor's: the failing question, its trace id and the count will differ. No run scored
false? Send the traffic once or twice more (`uv run python examples/send_traffic.py`): about 1 run in 30 misses the
`Sources:` line. Still none: label one run `correct = false` in 2.2 and copy its trace id (the trace page, top) for 2.3.

### 2.2 The review queue

Fill the queue the way you would every morning:
```bash
uv run python evals/review_queue.py              # last 24 hours, plus 3 random runs the evaluators passed
```
```text
created score config 'correct' (Boolean) and annotation queue 'daily-review'
+ cites_sources = false  trace 1c9f1358 | List the five largest EV battery makers and their market s
+ random sample          trace 4d29bf88 | How many kWh does an average household use per year in Ger
+ random sample          trace ce7f5bb8 | How much does a home EV charger cost to install?
+ random sample          trace 69218ab0 | How long does a heat pump last before it needs replacing?
keep it as a case: uv run python evals/add_from_trace.py 1c9f135818e5b99622ee9af0856895f7 --must-search --must-cite
40 production runs since 2026-12-12 12:10 UTC · 1 flagged · 3 sampled · queue daily-review
```
The first run creates the score config `correct` and the queue `daily-review` (by hand: **Human annotation → + New
queue**, with a new score config `correct`, data type Boolean). The next runs add only new items (`=` marks a run
already in the queue). Keep the `keep it as a case` line: it carries the **full** trace id for 2.3.

![queue](images/Q01_queue.png)

**Human annotation → daily-review → Process queue**: read each run, set `correct` and a one-line comment,
**Complete + next**:

![annotate](images/Q02_annotate.png)

### 2.3 The dataset: designed cases + the production failure

The 16 designed cases of `evals/cases.jsonl` go to Langfuse with a script (one Tavily search per case, ≈ 1 min;
running it again skips the items that exist). Then the production failure, with the command printed in 2.2:
```bash
uv run python evals/upload_dataset.py
uv run python evals/add_from_trace.py <full trace id from 2.2> --must-search --must-cite
```
```text
+ num-heat-pump-cop
…
+ def-lfp
dataset research-assistant-cases: 16 items
+ prod-1c9f1358: 'List the five largest EV battery makers and their market share.' expected={'must_search': True, 'must_cite': True} search_results=11
```
(The UI way: on the observation, **+ Add to dataset**.)

![dataset](images/D01_dataset_items.png)

1. 17 items; `prod-1c9f1358` links back to its trace (**Source**). Yours is `prod-<first 8 characters of your trace
   id>`. A run you labelled false by hand: use the flags that match what went wrong (`--must-calculate` too if it
   skipped the calculator).

## Check

- The queue `daily-review` holds the flagged run and the random sample; your labels are scores with source
  `ANNOTATION`.
- The dataset `research-assistant-cases` has 17 items.

## Why

- **Error analysis comes before new evaluators**: read real failing runs, then decide whether the agent, the prompt or
  the evaluator is wrong. Here the evaluator was right about the format, the judge passed the content: two signals,
  one person decides.
- The **random sample** of passed runs shows what the evaluators miss. Your labels next to the judge's scores are
  what Score Analytics compares to tell you whether the judge can be trusted ([Go further](05_go_further.md)).
- A dataset item stores **criteria**, not an answer text (two good answers never match word for word), and the
  search results the agent saw: the gate replays them, so a red build means the agent changed, not the web.

**Next:** [Part 3 — experiment: baseline and candidate](03_experiment_and_baseline.md)
