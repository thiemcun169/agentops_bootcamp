# Part 1 — Production traces and online evaluators (≈ 15 min)

> [← back to the README](../README.md)

**You learn:** how production traffic is kept apart from your laptop's, which observation an evaluator reads, and
when to use a code evaluator or an LLM judge.

## Read the files first

| File | Where | What to notice |
|---|---|---|
| `compose.yaml` | `agent-api` → `environment` | `LANGFUSE_TRACING_ENVIRONMENT: production`: this service stands in for the deployed one |
| `src/research_assistant/api/routers/runs.py` | lines 43–66 | one root observation `agent-run` per run: input `{"question"}`, output `{"answer", "tools"}` |
| `src/research_assistant/agent/agent.py` | `load_prompt` | `get_prompt(name, label="production")`, read for every run (cache 60 s) |
| `evals/online/cites_sources.py` | all | a code evaluator: standard library only, no network, at most 2 s |
| `prompts/judge_answers_question.txt` | all | one criterion, a boolean verdict, "if you are unsure, pass" |

## Do it

### 1.1 Run the service as production and send traffic

```bash
docker compose up -d --build
docker compose logs agent-api | grep "agent ready"
uv run python examples/send_traffic.py          # 10 questions of examples/traffic.txt, 3 at a time
```

```text
agent ready in 748 ms: model=openai:gpt-6-luna prompt=research-assistant v1 (label production) checkpointer=postgres langfuse_env=production

trace 4d11b0b9 research-assistant v1 |  10.6 s tools=3 | How long does a heat pump last before it needs replacing?
trace 0e9193d2 research-assistant v1 |   7.6 s tools=2 | What share of new cars sold in Norway are electric?
trace 3e21c53e research-assistant v1 |  38.1 s tools=24 | Compare the yearly running cost of a heat pump, a gas boil
trace 1c9f1358 research-assistant v1 |  13.1 s tools=4 | List the five largest EV battery makers and their market s
…
```

Langfuse → **Tracing**, filter **Environment = production**, open one trace:

![production trace](images/T01_trace_production.png)

1. Environment `production`; your laptop's runs (`uv run research-assistant "…"`) are `development`.
2. The root observation `agent-run`: the question as input, the answer and the tools as output.
3. Each model call is linked to the prompt `research-assistant` version 1.

### 1.2 Code evaluator `cites_sources` (every run)

**Evaluators → + Set up evaluator → Code evaluator**: name `cites_sources`, language Python, paste
`evals/online/cites_sources.py`. Before saving, test it on a real observation (**Run test on this sample**).

![code evaluator](images/E01_code_evaluator.png)

### 1.3 LLM judge `answers_question` (half of the runs)

**Evaluators → + Set up evaluator → LLM-as-a-Judge → Create custom evaluator**: name `answers_question`, paste
`prompts/judge_answers_question.txt`, output **Boolean**, model `gpt-6-luna` (your LLM connection). In **Map variables
to data**: `question` → Input, JSON path `$.question`; `answer` → Output, JSON path `$.answer`.

![judge mapping](images/E02_judge_mapping.png)

### 1.4 Rules: which observations get scored

For each evaluator, **Add rule** (target: observations):

| Setting | `cites_sources` | `answers_question` |
|---|---|---|
| Filter | Is Root Observation = true · Environment any of `production` · Trace Name any of `agent-run` | same |
| Sampling | 100 % (free) | 50 % (each call costs tokens) |

![rules](images/E03_rules.png)

Send the traffic again: `uv run python examples/send_traffic.py`.

## Check

After a minute the scores are on the observations (source `EVAL`):

```text
cites_sources     20 scores · 1 false   trace 1c9f1358  "no Sources: line with a URL"
answers_question  10 scores · 0 false   (50 % of the runs)
```

![scores on the trace](images/E04_scores_on_trace.png)

1. `cites_sources = false` on the run about EV battery makers: the answer ends with `**Source:** https://…` instead
   of a `Sources:` line.
2. The judge's reason, one sentence: the answer gives the five makers and their shares, so it passes.

## Why

- **Environments** keep one project's traffic apart: the rules score `production` only, so laptop tests and CI
  experiments (`sdk-experiment`) never mix into the production numbers.
- Evaluators run on **observations** (trace-level evaluators are deprecated on Langfuse Cloud since 16/11/2026). The
  root observation `agent-run` carries everything they need, so the rule selects only that one.
- Put each check where it is cheapest: what code can check (format, a URL, a tool call) runs on 100 % of runs for
  free; a judge (~$0.01–0.10 per call) runs on a sample. Both disagree here: that is Part 2's job.

**Next:** [Part 2 — triage: review queue and dataset](02_triage_and_dataset.md)
